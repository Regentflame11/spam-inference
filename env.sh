project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export KUBECONFIG="$project_dir/.kubeconfig"
export PATH="$project_dir/.tools:$PATH"
