#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./env.sh
cluster=spam-inference
context=kind-$cluster

if ! kind get clusters | grep -Fxq "$cluster"; then
    kind create cluster --name "$cluster" --image kindest/node:v1.34.0 --wait 120s
else
    kind export kubeconfig --name "$cluster"
fi

docker build -t spam-inference:local .
kind load docker-image spam-inference:local --name "$cluster"
kubectl --context "$context" apply -k .
kubectl --context "$context" -n "$cluster" rollout restart deployment/classifier
for deployment in classifier prometheus grafana; do
    kubectl --context "$context" -n "$cluster" rollout status "deployment/$deployment" --timeout=180s
done
echo "Run source ./env.sh to use this cluster in your shell."
