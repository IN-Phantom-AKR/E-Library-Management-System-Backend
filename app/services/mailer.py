def send_reservation_notification(user_email: str, book_title: str):
    print(f"[mailer] To: {user_email} — '{book_title}' is now available.")