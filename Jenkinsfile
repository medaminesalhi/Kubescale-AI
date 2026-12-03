
pipeline {

    agent {
        label 'linux && mlops'
    }

    options {
        timestamps()
        disableConcurrentBuilds()
        skipDefaultCheckout(true)
        buildDiscarder(logRotator(numToKeepStr: '10'))
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        PYTHONUNBUFFERED = '1'
        PIP_DISABLE_PIP_VERSION_CHECK = '1'
        VENV = '.ci-venv'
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
                    "$VENV/bin/python" -m pip install \
                        --upgrade pip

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

            echo 'CI pipeline completed successfully.'
        }

        failure {

            echo 'CI pipeline failed. Deployment blocked.'
        }
    }
}
