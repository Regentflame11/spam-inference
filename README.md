# Spam inference service

A CPU-only FastAPI service that classifies SMS messages as spam or ham. The local Kubernetes deployment runs two replicas. Prometheus scrapes each pod separately, and Grafana displays traffic, errors, latency and replica availability.

## Run locally

Use Python 3.12 or newer. The trained weights are included.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
uvicorn app:app --host 127.0.0.1 --port 8000
```

From another terminal, send a sample prediction.

```bash
curl -fsS http://127.0.0.1:8000/predict -H 'Content-Type: application/json' -d '{"text":"FREE prize! Call now to claim your cash reward!"}'
curl -fsS http://127.0.0.1:8000/metrics
```

The API accepts 1–4096 characters after trimming whitespace. Invalid input returns HTTP 422. The service counts predictions by outcome and records request duration. It does not put message text in metrics.

## Run on Kubernetes

Use Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/) and [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl/). The scripts also use local copies of kind and kubectl in `.tools/` when available. Start Docker, then run the following from the project root in Bash.

```bash
./deploy.sh
source ./env.sh
kubectl -n spam-inference get pods
```

The script creates a local kind cluster named `spam-inference`, builds the image, loads it into the cluster and applies the manifests with Kustomize. It uses a project-local kubeconfig. The classifier uses `/readyz` for traffic routing and `/healthz` for liveness. A headless service lets Prometheus discover both pods.

Start these port forwards in separate terminals after running `source ./env.sh` in each.

```bash
kubectl -n spam-inference port-forward svc/classifier 8000:8000
kubectl -n spam-inference port-forward svc/prometheus 9090:9090
kubectl -n spam-inference port-forward svc/grafana 3000:3000
```

Open the [Grafana dashboard](http://localhost:3000/d/spam-inference) and [Prometheus alerts](http://localhost:9090/alerts). Grafana has anonymous viewer access for this local demo. The monitoring data is temporary. Keep these services on loopback.

## Run the failure demo

```bash
source ./env.sh
python3 demo.py
```

The script checks that both replicas are ready, then starts a temporary client pod. It sends roughly ten requests per second through the Kubernetes Service, deletes one classifier pod after five seconds and measures the time until two replicas are ready again. It prints the number of failed requests across the 30-second run. The independent client avoids losing the test when a forwarded pod terminates.

The measured time includes Kubernetes API and polling delays. A zero failure count means the remaining replica served the measured traffic. Client connection failures can occur before a request reaches the API, so the client count and server error rate may differ.

To trigger an alert deliberately, run `python3 demo.py --invalid`. It sends empty messages for 40 seconds. The high-error alert fires when invalid inputs and server errors exceed 5% for 15 seconds with at least 20 requests in the previous minute. The availability alert fires after 15 seconds with no reachable replicas. The alert rules can also be checked with `promtool test rules monitoring/alerts.test.yml`.

Stop the port forwards with Ctrl+C. To remove the entire demo cluster and its temporary data, run `kind delete cluster --name spam-inference`.

## Observed results

Two 30-second runs on a local single-node kind cluster (Kubernetes 1.34.0) on 27 December 2026. Each run deleted one of two classifier pods while sending requests through the Service.

| Run | Time to two ready replicas | Total requests | Failed requests |
| --- | ---: | ---: | ---: |
| 1 | 2.08 s | 291 | 4 |
| 2 | 2.02 s | 300 | 0 |

The first run started before the monitoring deployments were ready. The second ran with both Prometheus and Grafana ready. These are individual test results, and the recovery time can vary by machine and load.

## Model and evaluation

The classifier uses multinomial Naive Bayes with Laplace smoothing. The training script normalizes and deduplicates messages before splitting them 80/20 with seed 42. Rebuild the weights with `python3 train.py`. The script checks the archive checksum and writes the learned token weights and class prior to `model.json`.

| Training messages | Held-out messages | Spam precision | Spam recall | Accuracy |
| --- | --- | --- | --- | --- |
| 4,127 | 1,032 | 93.33% | 90.32% | 98.06% |

These results describe one held-out split of an English SMS dataset.

Source data from Tiago Almeida and José María Gómez Hidalgo, [SMS Spam Collection](https://doi.org/10.24432/C5CC84), UCI Machine Learning Repository, 2012. Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The included weights are derived from the normalized, deduplicated training split. The raw messages are excluded from the repository and image.

## License

The source code in this repository is licensed under the [MIT License](LICENSE). The derived model weights in `model.json` remain subject to the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license of the underlying dataset noted above.
