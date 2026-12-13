# Coderr

Backend for a freelancer platform, built with Django REST Framework.
Business users publish offers (with basic/standard/premium details),
customers order them and review business users.

## Tech stack

- Django 6.1.1
- Django REST Framework 3.18.1
- django-filter 26.1
- django-cors-headers 4.9.0
- python-dotenv 1.2.4 (loads `SECRET_KEY` and `DEBUG` from `.env`)
- Pillow 12.3.0
- SQLite (default database)

## Setup (Windows, PowerShell)

```powershell
git clone https://github.com/FurkanAy97/Coderr.git
cd Coderr
python -m venv env
.\env\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # then set SECRET_KEY in .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The API is then available at `http://127.0.0.1:8000/api/`.

## Run tests

```powershell
python manage.py test
```

## Project structure

| App | Responsibility |
|-----|----------------|
| `auth_app` | Registration and login |
| `profiles_app` | User profiles |
| `offers_app` | Offers and offer details |
| `orders_app` | Orders and order counts |
| `reviews_app` | Reviews |
| `base_info_app` | Platform statistics |

Dependency direction is `profiles_app <- offers_app <- orders_app`;
`reviews_app` and `base_info_app` are independent of each other.

## Authentication

Token authentication. Get a token via `registration/` or `login/` and send it
with every protected request:

```
Authorization: Token <token>
```

## Notes

- **Guest users:** The frontend's guest logins (customer `cus` and business
  `bus`) are normal users. They must be registered first via
  `registration/` before they can log in.
- **Uploaded files are not served:** Profile files and offer images are
  stored in `user_files/` and `offers/`, but `MEDIA_URL` is not configured,
  so the files are not reachable through the API.

## Endpoints

All paths are prefixed with `/api/`.

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `registration/` | None | Register a user (customer or business) and get a token |
| POST | `login/` | None | Log in and get a token |
| GET | `profile/<user_id>/` | Token | Get a profile |
| PATCH | `profile/<user_id>/` | Token (own profile) | Update own profile |
| GET | `profiles/business/` | Token | List business profiles |
| GET | `profiles/customer/` | Token | List customer profiles |
| GET | `offers/` | None | List offers (filter, search, pagination) |
| POST | `offers/` | Token (business) | Create an offer with 3 details |
| GET | `offers/<id>/` | Token | Get an offer |
| PATCH | `offers/<id>/` | Token (owner, business) | Update an offer |
| DELETE | `offers/<id>/` | Token (owner, business) | Delete an offer |
| GET | `offerdetails/<id>/` | Token | Get an offer detail |
| GET | `orders/` | Token | List own orders (as customer or business) |
| POST | `orders/` | Token (customer) | Create an order from an offer detail |
| GET | `orders/<id>/` | Token | Get an own order |
| PATCH | `orders/<id>/` | Token (business of the order) | Update the order status |
| GET | `order-count/<business_user_id>/` | Token | Number of in-progress orders of a business user |
| GET | `completed-order-count/<business_user_id>/` | Token | Number of completed orders of a business user |
| GET | `reviews/` | Token | List reviews (`business_user_id`, `reviewer_id`, `ordering=updated_at\|rating`) |
| POST | `reviews/` | Token (customer) | Create a review for a business user (one per business user) |
| PATCH | `reviews/<id>/` | Token (reviewer) | Update rating or description |
| DELETE | `reviews/<id>/` | Token (reviewer) | Delete a review |
| GET | `base-info/` | None | Platform statistics (reviews, average rating, business profiles, offers) |
