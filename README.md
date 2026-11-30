# Hotel Booking API

A backend RESTful API for hotel, room, booking, payment/cancellation lifecycle, and review management built with **Django 5.1**, **Django REST Framework**, and **PostgreSQL**, containerized with **Docker Compose**.

## Tech Stack

- **Backend:** Python, Django 5.1, Django REST Framework (DRF)
- **Database:** PostgreSQL (`postgres:16-alpine`)
- **Authentication:** JWT (`access` / `refresh` tokens)
- **Static Files:** `WhiteNoise` + Gunicorn
- **API Documentation:** Swagger UI (`/api/docs/`)
- **Containerization & CI:** Docker, Docker Compose, GitHub Actions

## Features

- **User Authentication:** Registration, JWT login, and token refresh (`/api/auth/register/`, `/api/auth/login/`, `/api/auth/refresh/`).
- **Hotels & Rooms Management:** CRUD endpoints for hotels and rooms (`/api/hotels/`, `/api/rooms/`) with staff/admin permissions for write operations.
- **Room Filtering & Availability:** Filter rooms by city, amenities/services (e.g., breakfast, Wi-Fi, parking, pool), guest capacity, and check-in/check-out date availability.
- **Booking Lifecycle:** Create bookings and manage status transitions (`pending`, `paid`, `cancelled`) via `/api/bookings/`, `/api/bookings/{id}/pay/`, and `/api/bookings/{id}/cancel/`.
- **Reviews & Ratings:** Submit and view `1–5` star reviews per room (`/api/rooms/{room_id}/reviews/`).

## Quick Start with Docker Compose

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/](https://github.com/)<your-username>/hotel-booking-api.git
   cd hotel-booking-api