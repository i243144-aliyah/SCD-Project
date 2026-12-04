# Jenkins on minikube

Start the existing `idea-validator` cluster with the registry addon enabled and the
application already deployed. Jenkins uses the host Docker socket to build and push
images. The socket grants control of the host Docker daemon. Keep this controller local
and configure it to build only the trusted repository's protected `main`.
GitHub Actions checks PRs before they merge. Jenkins deploys the merged commit.

The required Java 17 Jenkins release resolves older Pipeline dependencies.
Use this local controller only with trusted Pipeline code. Current patched
versions of the flagged dependencies require a newer Jenkins core.

## Start Jenkins

Choose a local administrator name and password, then run the following from the
repository root.

```bash
read -rp 'Jenkins admin name: ' JENKINS_ADMIN_ID
read -rsp 'Jenkins admin password: ' JENKINS_ADMIN_PASSWORD
echo
export JENKINS_ADMIN_ID JENKINS_ADMIN_PASSWORD
scripts/jenkins_up.sh
unset JENKINS_ADMIN_ID JENKINS_ADMIN_PASSWORD
```

Open http://127.0.0.1:8081 and sign in. The start script builds the image,
regenerates the read-only kubeconfig, and checks access to Docker and Kubernetes.
Jenkins home persists in the `idea-jenkins-home` Docker volume.
Run the start script again after recreating the minikube node or rotating its
certificates. To stop Jenkins, run `docker stop idea-jenkins`.

## Configure the job after P07 merges

1. For authenticated checkout, open **Manage Jenkins → Credentials → System →
   Global credentials (unrestricted) → Add Credentials**. Set **Kind** to
   **Username with password**. Enter your GitHub username in **Username** and
   your repository-scoped token with read access to repository contents in
   **Password**. Set **ID** to `idea-github-read` and click **Create**.
   Public repositories also support unauthenticated checkout.
2. On the dashboard click **New Item**, enter `idea-validator`, select
   **Pipeline**, then click **OK**.
3. Under **Pipeline**, set **Definition** to **Pipeline script from SCM**, and
   **SCM** to **Git**. Set **Repository URL** to the project's HTTPS clone URL.
   Select **idea-github-read** under **Credentials** if you added it.
4. In **Branches to build**, set the single **Branch Specifier** to
   `*/main`. Set **Script Path** to `Jenkinsfile`. Click **Save**.
5. Click **Build Now** to register the Jenkinsfile's triggers. Open the
   build number and click **Console Output**. The Jenkinsfile enables **Poll
   SCM** on `H/2 * * * *` and nightly **Build periodically** on
   `H 2 * * *`. No GitHub webhook is required.
6. For a rollback demonstration, click **Build with Parameters**, tick
   **FORCE_SMOKE_FAIL**, and click **Build**. In **Console Output**, verify
   the forced smoke failure, successful rollback, and failed build status.

## Run the stages locally

With the existing cluster running and local `main` at `origin/main`, run:

```bash
scripts/ci_local.sh
FORCE_SMOKE_FAIL=1 scripts/ci_local.sh
```

Run these checks when the Jenkins deployment job is idle. The scripts discover the
registry's Docker-published loopback port. Minikube pulls from its
`localhost:5000` registry, and each deployment uses a commit tag plus the pushed
image digest. On deployment or smoke failure, the pipeline reapplies the
previous image references and waits for their rollouts. The nightly **Eval**
stage calls `scripts/check_eval.sh`, which prints `TODO(P30)`.

Jenkins SCM polling is verified with a docs-only merge to `main`.
