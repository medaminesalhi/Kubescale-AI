
pipeline {

    agent {
        label 'linux && mlops'
    }

    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        skipStagesAfterUnstable()
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 45, unit: 'MINUTES')
    }

    parameters {
        booleanParam(
            name: 'DEPLOY_PREDICTION',
            defaultValue: false,
            description: 'Deploy Prediction Service after successful CI'
        )
    }

    environment {
        PYTHONUNBUFFERED = '1'
        PIP_DISABLE_PIP_VERSION_CHECK = '1'
        VENV = '.ci-venv'
    }
    triggers {
        pollSCM('H/5 * * * *')
    }
    stages {

        stage('Checkout') {

            steps {

                checkout scm

                sh '''
                    echo "Repository commit:"
                    git log -1 --oneline
                '''
            }
        }

        stage('Prepare Environment') {

            steps {

                sh '''
                    python3 --version

                    python3 -m venv --clear "$VENV"

                    mkdir -p reports/ci

                    rm -f reports/ci/junit.xml
                    rm -f reports/ci/coverage.xml
                '''
            }
        }

        stage('Install Dependencies') {

            steps {

                sh '''
                    "$VENV/bin/python" -m pip install --upgrade pip

                    "$VENV/bin/python" -m pip install \
                        -r requirements/ci.txt

                    "$VENV/bin/python" -m pip check
                '''
            }
        }

        stage('Code Validation') {

            steps {

                sh '''
                    "$VENV/bin/python" -m compileall \
                        -q apps/prediction src tests/prediction
                '''
            }
        }

        stage('Automated Tests') {

            steps {

                sh '''
                    "$VENV/bin/python" -m pytest \
                        --cov=apps.prediction \
                        --cov-fail-under=80 \
                        --cov-report=term-missing \
                        --cov-report=xml:reports/ci/coverage.xml \
                        --junitxml=reports/ci/junit.xml
                '''
            }
        }

        stage('Validate Deployment Access') {

            when {
                expression {
                    return params.DEPLOY_PREDICTION
                }
            }

            steps {

                sh '''
                    set -eu

                    ansible-playbook --version

                    unset DOCKER_CONTEXT

                    export DOCKER_HOST=ssh://vagrant@192.168.56.10

                    docker info

                    cd infrastructure/ansible

                    ansible \
                        -i inventories/lab/hosts.yml \
                        'k8s_control_plane:k8s_workers' \
                        -m ping \
                        -e "ansible_ssh_private_key_file=$HOME/.ssh/id_ed25519"
                '''
            }
        }

        stage('Continuous Deployment') {

            when {
                expression {
                    return params.DEPLOY_PREDICTION
                }
            }

            steps {

                sh '''
                    set -eu

                    unset DOCKER_CONTEXT

                    export DOCKER_HOST=ssh://vagrant@192.168.56.10

                    export USER="$(id -un)"

                    VERSION="ci-${BUILD_NUMBER}-$(git rev-parse --short HEAD)"

                    cd infrastructure/ansible

                    ansible-playbook \
                        -i inventories/lab/hosts.yml \
                        playbooks/prediction.yml \
                        -e '{"prediction_local_become":false}' \
                        -e "ansible_ssh_private_key_file=$HOME/.ssh/id_ed25519" \
                        -e "prediction_version=$VERSION"

                    echo "Deployed image version: $VERSION"
                '''
            }
        }

    }

    post {

        always {

            junit(
                testResults: 'reports/ci/junit.xml',
                allowEmptyResults: true
            )

            archiveArtifacts(
                artifacts: 'reports/ci/*.xml',
                allowEmptyArchive: true
            )
        }

        success {

            echo 'Pipeline completed successfully.'
        }

        failure {

            echo 'Pipeline failed. Inspect the failed stage.'
        }
    }
}
