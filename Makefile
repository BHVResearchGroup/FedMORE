dev-up:
	sudo docker-compose -f docker-compose.dev.yml -f docker-compose.traefik.yml up -d
dev-down:
	sudo docker-compose -f docker-compose.dev.yml -f docker-compose.traefik.yml down
dev-build:
	sudo docker-compose -f docker-compose.dev.yml -f docker-compose.traefik.yml build
dev-makemigrations:
	sudo docker-compose -f docker-compose.dev.yml exec web python manage.py makemigrations
dev-migrate:
	sudo docker-compose -f docker-compose.dev.yml exec web python manage.py migrate
dev-collectstatic:
	sudo docker-compose -f docker-compose.dev.yml exec web python manage.py collectstatic --noinput
dev-logs-web:
	sudo docker-compose -f docker-compose.dev.yml logs -f web
dev-logs-celery:
	sudo docker-compose -f docker-compose.dev.yml logs -f celery_worker
dev-shell-web:
	sudo docker-compose -f docker-compose.dev.yml exec web sh
dev-shell-celery:
	sudo docker-compose -f docker-compose.dev.yml exec celery_worker sh


prod-up:
	sudo docker-compose -f docker-compose.prod.yml -f docker-compose.traefik.yml up -d
prod-down:
	sudo docker-compose -f docker-compose.prod.yml -f docker-compose.traefik.yml down
prod-build:
	sudo docker-compose -f docker-compose.prod.yml -f docker-compose.traefik.yml build
prod-makemigrations:
	sudo docker-compose -f docker-compose.prod.yml exec web python manage.py makemigrations
prod-migrate:
	sudo docker-compose -f docker-compose.prod.yml exec web python manage.py migrate
prod-collectstatic:
	sudo docker-compose -f docker-compose.prod.yml exec web python manage.py collectstatic --noinput
prod-logs-web:
	sudo docker-compose -f docker-compose.prod.yml logs -f web
prod-logs-celery:
	sudo docker-compose -f docker-compose.prod.yml logs -f celery_worker
prod-shell-web:
	sudo docker-compose -f docker-compose.prod.yml exec web sh
prod-shell-celery:
	sudo docker-compose -f docker-compose.prod.yml exec celery_worker sh