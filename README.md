# Food Menu Management

A Django app for browsing a food catalog, managing menu items, and placing and tracking orders.

## Features

- Browse and filter food items by category.
- Register, log in, and manage a profile.
- Add, update, and remove owned menu items.
- Place orders with stock checks and view order history.
- Use the REST API for items and orders, with JWT authentication and API documentation.

## Tech stack

Python, Django, Django REST Framework, PostgreSQL, Tailwind CSS, and plain JavaScript.

## Run locally

1. Create a virtual environment and install dependencies from the repository root:

   ```powershell
   py -m venv env
   .\env\Scripts\Activate.ps1
   python -m pip install -r mysite\requirements.txt
   ```

2. Copy `mysite\.env.example` to `mysite\.env` and set your PostgreSQL database values and `SECRET_KEY`.

3. From the repository root, run migrations and start the server:

   ```powershell
   Set-Location mysite
   ..\env\Scripts\python.exe manage.py migrate
   ..\env\Scripts\python.exe manage.py runserver
   ```

## Run tests

Configure the local environment and PostgreSQL database, then from the `mysite` directory run:

```powershell
..\env\Scripts\python.exe manage.py test
```
