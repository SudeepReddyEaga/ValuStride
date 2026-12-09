pipeline {

    agent any

    environment {
        IMAGE_NAME = "sudeepkumarreddyeaga/valustride"
        IMAGE_TAG = "latest"
        TRIVY_ISSUE_THRESHOLD = "10"
        TRIVY_HIGH_THRESHOLD = "5"
        TRIVY_FAIL_ON_CRITICAL = "true"
    }

    stages {

        stage('Checkout Code') {
            steps {
                checkout scm
            }
        }

        stage('Verify Workspace') {
            steps {
                sh '''
                    echo "Current Directory:"
                    pwd

                    echo "Workspace Contents:"
                    ls -la
                    ls -la app/ k8s/
                '''
            }
        }

        stage('Build Docker Image') {
            steps {
                sh '''
                    set -e
                    docker build -t "$IMAGE_NAME:$IMAGE_TAG" .
                '''
            }
        }

        stage('Trivy Security Scan') {
            steps {
                sh '''
                    set -e
                    TARGET_IMAGE="$IMAGE_NAME:$IMAGE_TAG"
                    echo "========================================================"
                    echo "Running Trivy Vulnerability Scan on: $TARGET_IMAGE"
                    echo "========================================================"

                    if command -v trivy >/dev/null 2>&1; then
                        trivy image --no-progress --format table --output trivy-report.txt "$TARGET_IMAGE"
                        trivy image --no-progress --format json --output trivy-report.json "$TARGET_IMAGE"
                    else
                        echo "Local trivy CLI not found; falling back to aquasec/trivy container..."
                        docker run --rm \
                            -v /var/run/docker.sock:/var/run/docker.sock \
                            -v trivy-cache:/root/.cache/ \
                            aquasec/trivy:latest image --no-progress --format table "$TARGET_IMAGE" > trivy-report.txt
                        docker run --rm \
                            -v /var/run/docker.sock:/var/run/docker.sock \
                            -v trivy-cache:/root/.cache/ \
                            aquasec/trivy:latest image --no-progress --format json "$TARGET_IMAGE" > trivy-report.json
                    fi

                    cat trivy-report.txt

                    PYTHON_BIN=$(command -v python3 || command -v python || true)
                    if [ -z "$PYTHON_BIN" ]; then
                        echo "ERROR: python3/python is required to evaluate Trivy JSON report."
                        exit 1
                    fi

                    "$PYTHON_BIN" - <<'EOF'
import json
import os
import sys

report_path = "trivy-report.json"
issue_threshold = int(os.getenv("TRIVY_ISSUE_THRESHOLD", "10"))
high_threshold = int(os.getenv("TRIVY_HIGH_THRESHOLD", "5"))
fail_on_critical = os.getenv("TRIVY_FAIL_ON_CRITICAL", "true").lower() == "true"

with open(report_path, "r", encoding="utf-8") as f:
    data = json.load(f)

counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "UNKNOWN": 0}
vulns = []

for result in data.get("Results") or []:
    target = result.get("Target", "unknown")
    for v in result.get("Vulnerabilities") or []:
        sev = (v.get("Severity") or "UNKNOWN").upper()
        counts[sev] = counts.get(sev, 0) + 1
        vulns.append((sev, v.get("VulnerabilityID", ""), v.get("PkgName", ""), v.get("InstalledVersion", ""), v.get("FixedVersion", "N/A"), target))

total = sum(counts.values())
critical = counts.get("CRITICAL", 0)
high = counts.get("HIGH", 0)
medium = counts.get("MEDIUM", 0)
low = counts.get("LOW", 0)
unknown = counts.get("UNKNOWN", 0)

print("\n==================== TRIVY SUMMARY ====================")
print(f"Total Issues : {total}")
print(f"  CRITICAL   : {critical}")
print(f"  HIGH       : {high}")
print(f"  MEDIUM     : {medium}")
print(f"  LOW        : {low}")
print(f"  UNKNOWN    : {unknown}")
print("=======================================================")

if total == 0:
    print("✅ IMAGE STATUS: SAFE — No vulnerabilities detected.")
    sys.exit(0)

is_critical_status = (
    critical > 0
    or high >= high_threshold
    or total >= issue_threshold
)

if is_critical_status:
    reasons = []
    if critical > 0:
        reasons.append(f"{critical} CRITICAL vulnerability/vulnerabilities found")
    if high >= high_threshold:
        reasons.append(f"{high} HIGH vulnerabilities (>= threshold {high_threshold})")
    if total >= issue_threshold:
        reasons.append(f"{total} total issues to resolve (>= threshold {issue_threshold})")
    print("🚨 IMAGE STATUS: CRITICAL — " + "; ".join(reasons) + ".")
    print("Please resolve the reported issues before pushing or deploying this image.")
    if fail_on_critical:
        sys.exit(1)
else:
    print(f"⚠️ IMAGE STATUS: ISSUES FOUND — {total} issue(s) detected (non-critical: HIGH={high}, MEDIUM={medium}, LOW={low}, UNKNOWN={unknown}).")
    print("Review trivy-report.txt to resolve remaining issues.")
EOF
                '''
            }
        }

        stage('Push Docker Image') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-credentials',
                    usernameVariable: 'DOCKER_USER',
                    passwordVariable: 'DOCKER_PASS'
                )]) {

                    sh '''
                        set -e
                        trap 'docker logout >/dev/null 2>&1 || true' EXIT

                        echo "Docker User = $DOCKER_USER"

                        echo "$DOCKER_PASS" | docker login -u "$DOCKER_USER" --password-stdin

                        docker push "$IMAGE_NAME:$IMAGE_TAG"
                    '''
                }
            }
        }

        stage('Deploy to Kubernetes') {
            steps {
                sh '''
                    set -e

                    export KUBECONFIG=/var/jenkins_home/.kube/config

                    kubectl apply --validate=false -f k8s/deployment.yml
                    kubectl apply --validate=false -f k8s/service.yml

                    kubectl rollout restart deployment valustride-deployment
                    kubectl rollout status deployment/valustride-deployment --timeout=180s
                '''
            }
        }

        stage('Verify Deployment') {
            steps {
                sh '''
                    export KUBECONFIG=/var/jenkins_home/.kube/config

                    echo "===== Nodes ====="
                    kubectl get nodes

                    echo "===== Pods ====="
                    kubectl get pods -o wide

                    echo "===== Services ====="
                    kubectl get svc

                    echo "===== Deployments ====="
                    kubectl get deployments
                '''
            }
        }
    }

    post {

        success {
            echo '✅ ValuStride CI/CD Pipeline Executed Successfully!'
        }

        failure {
            echo '❌ Pipeline Failed!'
        }

        always {
            archiveArtifacts artifacts: 'trivy-report.*', allowEmptyArchive: true
            echo 'Pipeline Finished.'
        }
    }
}