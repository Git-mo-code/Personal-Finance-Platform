"""Deliver account codes through an optional TLS SMTP server."""
from email.message import EmailMessage
import logging
import os
from queue import Queue, Full
import smtplib
import ssl
from threading import Thread


class SMTPMailer:
    def __init__(self):
        self.host = os.environ.get('FINANCE_SMTP_HOST', '')
        self.sender = os.environ.get('FINANCE_SMTP_FROM', '')
        self.username = os.environ.get('FINANCE_SMTP_USERNAME', '')
        self.password = os.environ.get('FINANCE_SMTP_PASSWORD', '')
        try:
            self.port = int(os.environ.get('FINANCE_SMTP_PORT', '465'))
        except ValueError:
            self.port = 0
        self.ready = bool(self.host and self.sender
                          and 1 <= self.port <= 65535
                          and bool(self.username) == bool(self.password))
        self.outbox = Queue(maxsize=12)
        if self.ready:
            Thread(target=self._deliver, name='finance-account-mail', daemon=True).start()

    def send(self, address, purpose, code):
        try:
            self.outbox.put_nowait((address, purpose, code))
        except Full:
            logging.getLogger(__name__).warning('Account email queue is full')

    def _deliver(self):
        while True:
            address, purpose, code = self.outbox.get()
            try:
                message = EmailMessage()
                message['From'] = self.sender
                message['To'] = address
                message['Subject'] = f'Personal Finance Platform: {purpose}'
                message.set_content(
                    f'Your one-time code is:\n\n{code}\n\n'
                    'Enter it in the application within 15 minutes. '
                    'If you did not ask for this code, you can ignore this message.')
                with smtplib.SMTP_SSL(self.host, self.port, timeout=8,
                                      context=ssl.create_default_context()) as connection:
                    if self.username:
                        connection.login(self.username, self.password)
                    connection.send_message(message)
            except (OSError, ValueError):
                logging.getLogger(__name__).warning('Account email delivery failed')
            finally:
                self.outbox.task_done()
