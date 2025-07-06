pipeline {
    agent any
    
    stages {
        stage('Docker Login') {
            steps {
                echo "connecting to local image registry"
                sh "echo ${DOCKER_REGISTRY_PASSWORD} | docker login ${DOCKER_REGISTRY_HOST} --username ${DOCKER_REGISTRY_USERNAME} --password-stdin"

            }
        }
        stage('create Docker image') {
            steps {
                echo "building docker image version carl_component v1.0} ..."
                sh "docker build -f Dockerfile -t ${DOCKER_REGISTRY_HOST}/prepare_prediction_middleware:v1.0.0 ."
                sh "docker build -f nginx/Dockerfile -t ${DOCKER_REGISTRY_HOST}/prepare_prediction_middleware_nginx:v1.0.0 ."
            }
        }
        stage('tag and push Docker image to registry') {
            steps {
                echo "pushing version banking_app v1.0 to registry at ${DOCKER_REGISTRY_HOST} ..."
                sh "docker push ${DOCKER_REGISTRY_HOST}/prepare_prediction_middleware:v1.0.0"
                sh "docker push ${DOCKER_REGISTRY_HOST}/prepare_prediction_middleware_nginx:v1.0.0"
            }
        }
        // stage('Deploy on host') {
        //     steps {
        //         sh 'env > .env'
        //         sh "docker compose -f docker-compose.dev.yml up -d --build"

        //     }
        // }
        
    }
}
