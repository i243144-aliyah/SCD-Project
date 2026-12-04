FROM docker:29.10.1-cli AS docker-cli
FROM registry.k8s.io/kubectl:v1.37.0 AS kubectl

FROM jenkins/jenkins:2.541.3-lts-jdk17
USER root
RUN apt-get update && apt-get install -y --no-install-recommends jq=1.7.1-6+deb13u4 \
    && rm -rf /var/lib/apt/lists/* \
    && git --version && curl --version
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-buildx /usr/local/libexec/docker/cli-plugins/docker-buildx
COPY --from=kubectl /bin/kubectl /usr/local/bin/kubectl
USER jenkins
COPY --chown=jenkins:jenkins jenkins/plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN JENKINS_UC=https://updates.jenkins.io jenkins-plugin-cli \
    --jenkins-update-center 'https://updates.jenkins.io/update-center.actual.json?version=2.541.3' \
    --plugin-file /usr/share/jenkins/ref/plugins.txt
COPY --chown=jenkins:jenkins jenkins/casc.yaml /usr/share/jenkins/ref/casc.yaml
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/ref/casc.yaml
