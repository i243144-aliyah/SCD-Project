#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
: "${JENKINS_ADMIN_ID:?Export JENKINS_ADMIN_ID before starting Jenkins}"
: "${JENKINS_ADMIN_PASSWORD:?Export JENKINS_ADMIN_PASSWORD before starting Jenkins}"
export JENKINS_ADMIN_ID JENKINS_ADMIN_PASSWORD

scripts/make_jenkins_kubeconfig.sh
name=idea-jenkins
image=idea/jenkins:2.541.3-jdk17
log=/tmp/build-idea-jenkins.log
status=0
timeout 900 docker build -f jenkins/Dockerfile -t "$image" . > "$log" 2>&1 || status=$?
tail -n 15 "$log"
(( status == 0 )) || exit "$status"

if docker container inspect "$name" >/dev/null 2>&1; then
    timeout 35 docker stop --timeout 25 "$name" >/dev/null
    docker rm "$name" >/dev/null
fi
timeout 30 docker run -d --name "$name" --network idea-validator \
    --memory 1536m --cpus 1 --group-add "$(stat -c '%g' /var/run/docker.sock)" \
    -p 127.0.0.1:8081:8080 \
    --mount type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock \
    --mount "type=bind,src=$PWD/jenkins/.runtime/kubeconfig,dst=/run/jenkins-kubeconfig,readonly" \
    --mount type=volume,src=idea-jenkins-home,dst=/var/jenkins_home \
    --env KUBECONFIG=/run/jenkins-kubeconfig \
    --env 'JAVA_OPTS=-Xmx768m -Djenkins.install.runSetupWizard=false' \
    --env JENKINS_ADMIN_ID --env JENKINS_ADMIN_PASSWORD "$image" >/dev/null

timeout 120 bash -c '
    until curl -fsS --max-time 3 http://127.0.0.1:8081/login >/dev/null 2>&1; do
        sleep 2
    done
' || { docker logs --tail 30 "$name" >&2; exit 1; }
echo 'Jenkins is reachable at http://127.0.0.1:8081'
timeout 15 docker exec "$name" docker ps
timeout 20 docker exec "$name" kubectl get nodes
