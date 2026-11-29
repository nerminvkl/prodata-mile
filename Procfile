web: python manage.py collectstatic --noinput && python manage.py migrate && gunicorn django_project.wsgi --bind 0.0.0.0:8000 --workers 2
