FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN DJANGO_DEBUG=false DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput

EXPOSE 8091
# Daphne serves both normal pages and the live-document WebSockets.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py seed_decks && exec daphne -b 0.0.0.0 -p 8091 config.asgi:application"]
