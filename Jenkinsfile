pipeline {
    agent any
    options {
        skipDefaultCheckout()
        disableConcurrentBuilds()
        timestamps()
    }
    triggers {
        pollSCM('H/2 * * * *')
        cron('H 2 * * *')
    }
    parameters {
        booleanParam(name: 'FORCE_SMOKE_FAIL', defaultValue: false,
                     description: 'Fail smoke deliberately and restore the previous deployment')
    }
    stages {
        stage('Checkout') {
            steps {
                script {
                    deleteDir()
                    def revision = checkout scm
                    env.GIT_BRANCH = revision.GIT_BRANCH
                    env.GIT_COMMIT = revision.GIT_COMMIT
                    env.IMAGE_TAG = revision.GIT_COMMIT.take(7)
                    env.CI_STATE_DIR = sh(script: 'mktemp -d', returnStdout: true).trim()
                }
                sh 'scripts/ci_local.sh checkout'
            }
        }
        stage('Build') {
            steps { sh 'scripts/ci_local.sh build' }
        }
        stage('Push') {
            steps { sh 'scripts/ci_local.sh push' }
        }
        stage('Deploy') {
            steps { sh 'scripts/ci_local.sh deploy' }
        }
        stage('Smoke') {
            steps {
                script {
                    withEnv(["FORCE_SMOKE_FAIL=${params.FORCE_SMOKE_FAIL ? '1' : '0'}"]) {
                        sh 'scripts/ci_local.sh smoke'
                    }
                }
            }
        }
        stage('Eval') {
            when { triggeredBy 'TimerTrigger' }
            steps { sh 'scripts/check_eval.sh' }
        }
    }
    post {
        unsuccessful {
            script {
                if (env.CI_STATE_DIR) {
                    if (sh(script: 'scripts/ci_local.sh rollback', returnStatus: true) != 0) {
                        env.KEEP_CI_STATE = 'true'
                        error("Rollback failed. Previous images are saved in ${env.CI_STATE_DIR}/previous.")
                    }
                }
            }
        }
        failure {
            echo 'Pipeline failed, nothing promoted'
        }
        cleanup {
            script {
                if (env.CI_STATE_DIR && env.KEEP_CI_STATE != 'true') {
                    sh 'rm -f -- "$CI_STATE_DIR/previous" "$CI_STATE_DIR/next" && rmdir -- "$CI_STATE_DIR"'
                }
            }
        }
    }
}
