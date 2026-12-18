pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    environment {
        DOCKERHUB_USER        = 'tayyebacodes'
        BACKEND_IMAGE         = 'tayyebacodes/todo-backend'
        STATS_IMAGE           = 'tayyebacodes/todo-stats'
        FRONTEND_IMAGE        = 'tayyebacodes/todo-frontend'
        SELENIUM_IMAGE        = 'todo-selenium-tests:latest'
        K8S_NAMESPACE         = 'todo-app'
        MONITORING_NAMESPACE  = 'monitoring'
        CLEANUP_DELAY_SECONDS = '30'
    }

    stages {
        // =====================================================================
        // Stage 1: Code Fetch [3 marks]
        // =====================================================================
        stage('1. Code Fetch') {
            steps {
                echo '=== Stage 1: Code Fetch ==='
                checkout scm
                script {
                    env.GIT_SHORT_SHA = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.IMAGE_TAG = "${env.BUILD_NUMBER}-${env.GIT_SHORT_SHA}"
                }
                sh '''
                    echo "Repository URL : $(git config --get remote.origin.url)"
                    echo "Current Branch : $(git rev-parse --abbrev-ref HEAD)"
                    echo "Commit SHA     : $(git rev-parse HEAD)"
                    echo "Latest Commit  : $(git log -1 --oneline)"
                    echo "Checkout Status:"
                    git status --short --branch
                '''
            }
        }

        // =====================================================================
        // Stage 2: Code Build [3 marks] (Docker as build agent)
        // =====================================================================
        stage('2. Code Build') {
            steps {
                echo '=== Stage 2: Building Microservices using Docker Build Agents ==='
                sh '''
                    set -e
                    echo "--- Building backend microservice (python:3.11-slim agent) ---"
                    docker run --rm -v "${WORKSPACE}/backend:/app" -w /app python:3.11-slim \
                        sh -c "pip install --no-cache-dir -q -r requirements.txt && pip install --no-cache-dir -q --no-deps -e . && python -m compileall -q src/"

                    echo "--- Building stats-service microservice (python:3.11-slim agent) ---"
                    docker run --rm -v "${WORKSPACE}/stats-service:/app" -w /app python:3.11-slim \
                        sh -c "pip install --no-cache-dir -q -r requirements.txt && python -m py_compile app.py"

                    echo "--- Building frontend microservice (node:18-alpine agent) ---"
                    docker run --rm -v "${WORKSPACE}/frontend:/app" -w /app -e GENERATE_SOURCEMAP=false node:18-alpine \
                        sh -c "npm install --silent && npm run build"
                    echo "All 3 microservices built successfully."
                '''
            }
        }

        // =====================================================================
        // Stage 3: Unit Testing [4 marks] (pytest + JUnit XML)
        // =====================================================================
        stage('3. Unit Testing') {
            steps {
                echo '=== Stage 3: Automated Unit Testing (pytest) ==='
                sh '''
                    set -e
                    rm -rf test-results && mkdir -p test-results && chmod 777 test-results

                    NET="todo-unit-net-${BUILD_NUMBER}"
                    PG="todo-unit-pg-${BUILD_NUMBER}"
                    cleanup_unit() {
                        docker rm -f "${PG}" >/dev/null 2>&1 || true
                        docker network rm "${NET}" >/dev/null 2>&1 || true
                    }
                    trap cleanup_unit EXIT

                    docker network create "${NET}" >/dev/null
                    docker run -d --name "${PG}" --network "${NET}" --network-alias postgres \
                        -e POSTGRES_USER=todouser -e POSTGRES_PASSWORD=todopass -e POSTGRES_DB=tododb \
                        postgres:15-alpine >/dev/null

                    for i in $(seq 1 25); do
                        if docker exec "${PG}" pg_isready -U todouser -d tododb >/dev/null 2>&1; then
                            sleep 2
                            break
                        fi
                        sleep 1
                    done
                    docker exec -i "${PG}" psql -U todouser -d tododb < backend/init.sql >/dev/null

                    echo "--- Running Backend Unit Tests (40 pytest cases) ---"
                    docker run --rm --network "${NET}" \
                        -e TEST_DATABASE_URL=postgresql://todouser:todopass@postgres:5432/tododb \
                        -e DATABASE_URL=postgresql://todouser:todopass@postgres:5432/tododb \
                        -v "${WORKSPACE}/backend:/app" \
                        -v "${WORKSPACE}/test-results:/results" \
                        -w /app python:3.11-slim \
                        sh -c "pip install --no-cache-dir -q -r requirements.txt && pip install --no-cache-dir -q --no-deps -e . && pytest -v tests/ --junitxml=/results/backend-junit.xml"

                    echo "--- Running Stats-Service Unit Tests (8 pytest cases) ---"
                    docker run --rm \
                        -v "${WORKSPACE}/stats-service:/app" \
                        -v "${WORKSPACE}/test-results:/results" \
                        -w /app python:3.11-slim \
                        sh -c "pip install --no-cache-dir -q -r requirements.txt && PYTHONPATH=/app pytest -v tests/ --junitxml=/results/stats-junit.xml"
                '''
            }
            post {
                always {
                    junit allowEmptyResults: false, testResults: 'test-results/*.xml'
                }
            }
        }

        // =====================================================================
        // Stage 4: Docker Image Creation [4 marks]
        // =====================================================================
        stage('4. Docker Image Creation') {
            steps {
                echo "=== Stage 4: Building, Tagging (${IMAGE_TAG}), and Pushing Docker Images ==="
                sh '''
                    set -e
                    docker build -t "${BACKEND_IMAGE}:${IMAGE_TAG}"  -t "${BACKEND_IMAGE}:latest"  backend
                    docker build -t "${STATS_IMAGE}:${IMAGE_TAG}"    -t "${STATS_IMAGE}:latest"    stats-service
                    docker build -t "${FRONTEND_IMAGE}:${IMAGE_TAG}" -t "${FRONTEND_IMAGE}:latest" frontend
                '''
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds', usernameVariable: 'DH_USER', passwordVariable: 'DH_PASS')]) {
                    sh '''
                        set -e
                        echo "${DH_PASS}" | docker login -u "${DH_USER}" --password-stdin
                        trap 'docker logout >/dev/null 2>&1 || true' EXIT
                        docker push "${BACKEND_IMAGE}:${IMAGE_TAG}"
                        docker push "${BACKEND_IMAGE}:latest"
                        docker push "${STATS_IMAGE}:${IMAGE_TAG}"
                        docker push "${STATS_IMAGE}:latest"
                        docker push "${FRONTEND_IMAGE}:${IMAGE_TAG}"
                        docker push "${FRONTEND_IMAGE}:latest"
                    '''
                }
            }
        }

        // =====================================================================
        // Stage 5: Functional Testing [6 marks] (Selenium WebDriver)
        // =====================================================================
        stage('5. Functional Testing (Selenium)') {
            steps {
                echo '=== Stage 5: Running Selenium WebDriver Functional Tests ==='
                sh '''
                    set -e
                    rm -rf selenium-results && mkdir -p selenium-results/screenshots && chmod -R 777 selenium-results
                    docker build -t "${SELENIUM_IMAGE}" tests

                    FNET="todo-func-net-${BUILD_NUMBER}"
                    FPG="todo-func-pg-${BUILD_NUMBER}"
                    FBE="todo-func-be-${BUILD_NUMBER}"
                    FST="todo-func-st-${BUILD_NUMBER}"
                    FFE="todo-func-fe-${BUILD_NUMBER}"

                    cleanup_func() {
                        docker rm -f "${FFE}" "${FST}" "${FBE}" "${FPG}" >/dev/null 2>&1 || true
                        docker network rm "${FNET}" >/dev/null 2>&1 || true
                    }
                    trap cleanup_func EXIT

                    docker network create "${FNET}" >/dev/null
                    docker run -d --name "${FPG}" --network "${FNET}" --network-alias postgres \
                        -e POSTGRES_USER=todouser -e POSTGRES_PASSWORD=todopass -e POSTGRES_DB=tododb \
                        postgres:15-alpine >/dev/null
                    for i in $(seq 1 25); do
                        if docker exec "${FPG}" pg_isready -U todouser -d tododb >/dev/null 2>&1; then
                            sleep 2
                            break
                        fi
                        sleep 1
                    done
                    docker exec -i "${FPG}" psql -U todouser -d tododb < backend/init.sql >/dev/null

                    docker run -d --name "${FBE}" --network "${FNET}" --network-alias backend \
                        -e DATABASE_URL=postgresql://todouser:todopass@postgres:5432/tododb \
                        "${BACKEND_IMAGE}:${IMAGE_TAG}" >/dev/null
                    docker run -d --name "${FST}" --network "${FNET}" --network-alias stats-service \
                        -e BACKEND_URL=http://backend:5000 \
                        "${STATS_IMAGE}:${IMAGE_TAG}" >/dev/null
                    docker run -d --name "${FFE}" --network "${FNET}" --network-alias frontend \
                        "${FRONTEND_IMAGE}:${IMAGE_TAG}" >/dev/null

                    sleep 6

                    docker run --rm --network "${FNET}" \
                        -e PYTHONPATH=/tests \
                        -e TEST_MODE=integration \
                        -e FRONTEND_URL=http://frontend:80 \
                        -e BACKEND_URL=http://backend:5000 \
                        -e DB_HOST=postgres \
                        -e DB_PORT=5432 \
                        -e POSTGRES_DB=tododb \
                        -e POSTGRES_USER=todouser \
                        -e POSTGRES_PASSWORD=todopass \
                        -e BROWSER=chrome \
                        -e HEADLESS=true \
                        -e IMPLICIT_WAIT=3 \
                        -e SCREENSHOT_ON_FAILURE=true \
                        -e SCREENSHOTS_DIR=/results/screenshots \
                        -v "${WORKSPACE}/selenium-results:/results" \
                        "${SELENIUM_IMAGE}" \
                        python -m pytest -v test_todo_crud.py -k "not mock_data_manipulation" \
                            --junitxml=/results/selenium-junit.xml \
                            --html=/results/selenium-report.html --self-contained-html
                '''
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'selenium-results/selenium-junit.xml'
                    publishHTML(target: [
                        allowMissing: true,
                        alwaysLinkToLastBuild: true,
                        keepAll: true,
                        reportDir: 'selenium-results',
                        reportFiles: 'selenium-report.html',
                        reportName: 'Selenium Functional Test Report'
                    ])
                    archiveArtifacts artifacts: 'selenium-results/screenshots/*, selenium-results/selenium-report.html', allowEmptyArchive: true
                }
            }
        }

        // =====================================================================
        // Stage 6: Kubernetes Deployment [15 marks]
        // =====================================================================
        stage('6. Kubernetes Deployment') {
            steps {
                echo '=== Stage 6: Deploying Microservices to Minikube Kubernetes Cluster ==='
                sh '''
                    set -e
                    kubectl apply -f k8s/00-namespace.yaml
                    kubectl -n "${K8S_NAMESPACE}" create secret generic postgres-secret \
                        --from-literal=POSTGRES_DB=tododb \
                        --from-literal=POSTGRES_USER=todouser \
                        --from-literal=POSTGRES_PASSWORD=todopass \
                        --from-literal=DATABASE_URL=postgresql://todouser:todopass@postgres:5432/tododb \
                        --dry-run=client -o yaml | kubectl apply -f -

                    kubectl apply -f k8s/02-postgres-init-configmap.yaml
                    kubectl apply -f k8s/03-postgres-storage.yaml
                    kubectl apply -f k8s/04-postgres-deployment.yaml
                    kubectl -n "${K8S_NAMESPACE}" rollout status deployment/postgres --timeout=120s

                    kubectl apply -f k8s/05-backend-deployment.yaml
                    kubectl apply -f k8s/06-stats-deployment.yaml
                    kubectl apply -f k8s/07-frontend-deployment.yaml
                    kubectl apply -f k8s/08-hpa.yaml

                    # Pin deployments to the freshly pushed DockerHub images from Stage 4
                    kubectl -n "${K8S_NAMESPACE}" set image deployment/backend       backend="${BACKEND_IMAGE}:${IMAGE_TAG}"
                    kubectl -n "${K8S_NAMESPACE}" set image deployment/stats-service stats-service="${STATS_IMAGE}:${IMAGE_TAG}"
                    kubectl -n "${K8S_NAMESPACE}" set image deployment/frontend      frontend="${FRONTEND_IMAGE}:${IMAGE_TAG}"

                    kubectl -n "${K8S_NAMESPACE}" rollout status deployment/backend       --timeout=120s
                    kubectl -n "${K8S_NAMESPACE}" rollout status deployment/stats-service --timeout=120s
                    kubectl -n "${K8S_NAMESPACE}" rollout status deployment/frontend      --timeout=120s

                    echo "=== Deployed Kubernetes Resources ==="
                    kubectl -n "${K8S_NAMESPACE}" get pods,svc,deploy,hpa,pvc
                    kubectl get pv postgres-pv

                    NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    echo "=== Verifying Live Endpoints at http://${NODE_IP}:30080 ==="
                    curl -fsS --max-time 15 --retry 5 --retry-delay 3 --retry-all-errors "http://${NODE_IP}:30080/health" ; echo ""
                    curl -fsS --max-time 15 --retry 5 --retry-delay 3 --retry-all-errors "http://${NODE_IP}:30080/stats-health" ; echo ""
                    curl -fsS --max-time 15 --retry 5 --retry-delay 3 --retry-all-errors "http://${NODE_IP}:30080/api/stats" ; echo ""
                '''
            }
        }

        // =====================================================================
        // Stage 7: Prometheus & Grafana Monitoring [12 marks]
        // =====================================================================
        stage('7. Prometheus & Grafana Monitoring') {
            steps {
                echo '=== Stage 7: Deploying & Verifying Prometheus + Grafana Monitoring ==='
                sh '''
                    set -e
                    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
                    helm repo update >/dev/null
                    kubectl create namespace "${MONITORING_NAMESPACE}" --dry-run=client -o yaml | kubectl apply -f -

                    helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
                        --namespace "${MONITORING_NAMESPACE}" \
                        -f monitoring/kube-prometheus-values.yaml \
                        --wait --timeout 5m

                    kubectl apply -f monitoring/todo-servicemonitor.yaml
                    kubectl -n "${MONITORING_NAMESPACE}" get pods,svc

                    NODE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    echo "=== Verifying Prometheus & Grafana Health ==="
                    curl -fsS --max-time 15 --retry 5 --retry-delay 3 --retry-all-errors -o /dev/null -w "Prometheus Ready HTTP: %{http_code}\n" "http://${NODE_IP}:30090/-/ready"
                    curl -fsS --max-time 15 --retry 5 --retry-delay 3 --retry-all-errors "http://${NODE_IP}:30300/api/health" ; echo ""
                '''
            }
        }

        // =====================================================================
        // Stage 8: Cleanup Stage [3 marks]
        // =====================================================================
        stage('8. Cleanup') {
            steps {
                echo "=== Stage 8: Waiting ${CLEANUP_DELAY_SECONDS}s for verification before cleanup ==="
                sh '''
                    set -e
                    sleep "${CLEANUP_DELAY_SECONDS}"

                    echo "--- Stopping and removing any residual app containers ---"
                    docker ps -a --filter "name=todo-" -q | xargs -r docker rm -f || true

                    echo "--- Deleting locally generated application Docker images ---"
                    docker rmi -f \
                        "${BACKEND_IMAGE}:${IMAGE_TAG}" \
                        "${STATS_IMAGE}:${IMAGE_TAG}" \
                        "${FRONTEND_IMAGE}:${IMAGE_TAG}" >/dev/null 2>&1 || true

                    echo "--- Removing Kubernetes application resources (Deployments, Services, HPA, PVC, PV) ---"
                    kubectl delete -f k8s/08-hpa.yaml --ignore-not-found
                    kubectl delete -f k8s/07-frontend-deployment.yaml --ignore-not-found
                    kubectl delete -f k8s/06-stats-deployment.yaml --ignore-not-found
                    kubectl delete -f k8s/05-backend-deployment.yaml --ignore-not-found
                    kubectl delete -f k8s/04-postgres-deployment.yaml --ignore-not-found
                    kubectl -n "${K8S_NAMESPACE}" delete pvc postgres-pvc --ignore-not-found
                    kubectl delete pv postgres-pv --ignore-not-found
                    kubectl delete -f k8s/02-postgres-init-configmap.yaml --ignore-not-found
                    kubectl -n "${K8S_NAMESPACE}" delete secret postgres-secret --ignore-not-found
                    kubectl delete namespace "${K8S_NAMESPACE}" --ignore-not-found --wait=true

                    echo "--- Removing Prometheus & Grafana monitoring components ---"
                    kubectl delete -f monitoring/todo-servicemonitor.yaml --ignore-not-found
                    helm uninstall monitoring -n "${MONITORING_NAMESPACE}" || true
                    kubectl delete namespace "${MONITORING_NAMESPACE}" --ignore-not-found --wait=true

                    echo "Cleanup stage completed successfully."
                '''
            }
        }
    }

    post {
        success {
            echo "PIPELINE SUCCEEDED: Build #${env.BUILD_NUMBER} (${env.IMAGE_TAG}) completed all 8 stages!"
        }
        failure {
            echo "PIPELINE FAILED at build #${env.BUILD_NUMBER} - subsequent stages halted."
        }
        always {
            sh 'docker ps -a --filter "name=todo-" -q | xargs -r docker rm -f >/dev/null 2>&1 || true'
        }
    }
}
