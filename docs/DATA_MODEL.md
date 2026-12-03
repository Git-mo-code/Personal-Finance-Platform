# Data model

## Logical entities

```mermaid
erDiagram
    USER ||--o{ TRANSACTION : records
    USER ||--o{ BUDGET : sets
    USER ||--o{ GOAL : tracks
    GOAL ||--o{ CONTRIBUTION : has
    USER ||--o{ IMPORT_BATCH : previews
```

A budget has one limit per user, month and category. Its progress is calculated
from matching expenses. A contribution belongs to a savings goal and is tracked
separately from income and expenses. An import batch stages rows for review.

## Physical SQLite schema

```mermaid
erDiagram
    USERS ||--o{ TRANSACTIONS : owns
    USERS ||--o| PLANS : owns
    USERS ||--o{ IMPORT_BATCHES : owns
    USERS {
        integer user_id PK
        text username UK
        text password_hash
        text email UK "nullable verified recovery address"
        text avatar
        blob avatar_image "nullable encrypted resized image"
        text display_name
        text start_page
        integer session_version
        text pending_email
        text email_code_hash
        real email_code_expires
        text reset_code_hash
        real reset_code_expires
    }
    TRANSACTIONS {
        integer transaction_id PK
        integer user_id FK
        blob payload "encrypted transaction fields"
    }
    PLANS {
        integer user_id PK,FK
        blob payload "encrypted budgets, goals and contributions"
    }
    IMPORT_BATCHES {
        text token PK
        integer user_id FK
        real created
        blob payload "encrypted preview rows"
    }
```

The app stores each user's budgets, goals and contributions in a single
Fernet-encrypted JSON document in `plans.payload`. Storing one document makes
encrypting and updating this related data together straightforward. The tradeoff
is that SQLite cannot query those fields individually or enforce their logical
relationships. The app validates them and updates the document in a transaction.
Independent encrypted rows would also be possible if SQL querying became more
important.

`users` stores account metadata, including the verified email, in ordinary
SQLite columns. Passwords are hashed, and only hashes and expiry times for the
one-time email/reset codes are stored. This change adds columns to the existing
user table. It does not create a fifth application table. SQLite may maintain
its own internal sequence table.
