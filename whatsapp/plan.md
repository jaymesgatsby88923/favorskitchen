# Favor's Kitchen – WhatsApp Cloud API Integration

## 1. Project Overview

Build a backend integration connecting Favor's Kitchen to the official Meta WhatsApp Business Platform (Cloud API).

The purpose of this integration is to allow customers to interact with Favor's Kitchen through WhatsApp, receive automated responses, and eventually place grocery orders and receive Square payment links.

The backend must be built using:

- Python
- FastAPI
- Supabase (PostgreSQL)
- Render for hosting
- Meta WhatsApp Cloud API
- Square API (future integration)

The initial implementation must focus on establishing reliable two-way communication between WhatsApp and the FastAPI backend.

## 2. Current Setup

The following has already been completed:

- A Meta Developer application has been created.
- The application is named `Send Payment Link`.
- WhatsApp has been added to the Meta application.
- A temporary WhatsApp access token has been generated.
- Meta's built-in webhook test successfully generated an event.
- A test WhatsApp message was successfully sent from Meta to a personal WhatsApp number.

Important: The Meta webhook simulator has been tested, but a real webhook endpoint hosted on Render has not yet been connected.

The existing WhatsApp Business App number must not be migrated, disconnected, or modified without explicit approval.

## 3. Phase 1: WhatsApp Webhook Integration

### 3.1 Webhook Verification

Create:

`GET /webhook/whatsapp`

Requirements:

- Accept Meta's webhook verification request.
- Read `hub.mode`, `hub.verify_token`, and `hub.challenge`.
- Compare the supplied verification token against an environment variable.
- Return the challenge as plain text when verification succeeds.
- Return HTTP 403 when verification fails.

### 3.2 Incoming Message Handler

Create:

`POST /webhook/whatsapp`

Requirements:

- Accept incoming Meta webhook payloads.
- Validate the payload structure.
- Identify incoming WhatsApp messages.
- Extract:
  - WhatsApp sender ID (`wa_id`)
  - Sender's display name, if available
  - Message ID
  - Message type
  - Message text, when applicable
  - Timestamp
  - Phone Number ID receiving the message
- Support text messages initially.
- Log unsupported message types without crashing.
- Return HTTP 200 promptly to Meta.
- Process message handling asynchronously where appropriate.

### 3.3 Webhook Security

Implement:

- Verification of `X-Hub-Signature-256` using the Meta App Secret and HMAC SHA-256.
- Constant-time signature comparison.
- Rejection of invalid signatures.
- Protection against duplicate webhook processing.
- Structured logging without exposing tokens or sensitive customer data.

### 3.4 Webhook Subscription

Document how to:

- Configure the Render webhook URL in Meta.
- Verify the callback URL.
- Subscribe the WhatsApp Business Account to the app.
- Subscribe to the `messages` webhook field.

The integration must not assume that a successful webhook simulator test means actual WhatsApp messages are subscribed and connected.

## 4. Phase 2: Outgoing WhatsApp Messages

Create a reusable WhatsApp messaging service.

Requirements:

- Send text messages through Meta's Cloud API.
- Support interactive buttons and list messages.
- Support message templates.
- Handle API errors and rate limits.
- Record outgoing message IDs.
- Implement retry handling for temporary failures.
- Avoid sending duplicate messages when processing retries.

Suggested service interface:

`send_text_message(recipient, message)`

`send_template_message(recipient, template_name, parameters)`

`send_interactive_message(recipient, interactive_payload)`

Use the Phone Number ID and access token from environment variables.

## 5. Phase 3: Customer Management

Use Supabase PostgreSQL.

Create or adapt a customer table with:

- Customer ID (UUID)
- WhatsApp phone number (unique)
- Customer display name
- First name
- Created timestamp
- Last interaction timestamp
- Default delivery address ID
- Customer status

Requirements:

- Identify customers by WhatsApp number.
- Automatically create a customer record when a new customer sends a message.
- Update the last interaction timestamp.
- Do not require passwords or conventional account registration.
- Support multiple saved delivery addresses per customer.
- Support one default address per customer.

Create a separate addresses table containing:

- Address ID
- Customer ID
- Address label
- Street address
- Apartment/unit
- City
- State
- ZIP code
- Delivery instructions
- Default address indicator

## 6. Phase 4: Initial Automated Conversation

Implement a basic conversation handler.

Initial behavior:

1. Customer sends `Hi`.
2. System identifies or creates the customer.
3. System responds with a welcoming message.
4. Present the available actions:
   - Shop groceries
   - View my orders
   - My rewards
   - Talk to someone

For this phase, these options can return placeholder responses. Do not build the complete shopping experience yet.

Conversation logic must be separated from webhook routing so additional features can be added without rewriting the webhook.

## 7. Phase 5: Square Integration Preparation

Prepare the architecture for future Square integration.

Square will eventually be the source of truth for:

- Product catalog
- Product variations
- Prices
- Physical inventory
- Payment links
- Payment status

The backend will eventually:

- Retrieve products and inventory from Square.
- Process incoming customer carts.
- Check availability.
- Allow manual order approval.
- Reserve inventory when an order is approved.
- Generate a Square payment link.
- Send the payment link through WhatsApp.
- Receive payment notifications from Square.

Do not implement actual Square payment processing in Phase 1.

## 8. Phase 6: Referral Programme Preparation

Prepare the database architecture for the following referral rules:

- New customers receive $5 off their first qualifying order.
- Referrers receive $5 credit when their referred customer completes a qualifying order.
- No minimum order requirement.
- Credits never expire.
- Self-referrals are prohibited.
- One referrer per new customer.
- Reverse credits for cancelled or fraudulent qualifying orders.
- Discount cannot exceed the eligible basket subtotal.
- Customer identity is based on WhatsApp phone number.

Do not implement the referral programme in Phase 1.

## 9. Environment Variables

Use environment variables for all credentials.

Expected configuration:

`WHATSAPP_ACCESS_TOKEN`

`WHATSAPP_PHONE_NUMBER_ID`

`WHATSAPP_BUSINESS_ACCOUNT_ID`

`WHATSAPP_VERIFY_TOKEN`

`WHATSAPP_APP_SECRET`

`WHATSAPP_API_VERSION`

`SUPABASE_URL`

`SUPABASE_SERVICE_ROLE_KEY`

`SQUARE_ACCESS_TOKEN` (future)

`SQUARE_ENVIRONMENT` (future)

Never commit credentials to GitHub.

Use a `.env.example` file containing variable names and placeholder values only.

## 10. Technical Requirements

- Use FastAPI.
- Use Pydantic models for request validation.
- Use a modular project structure.
- Use Supabase for persistent data.
- Implement asynchronous processing where beneficial.
- Use environment-based configuration.
- Include meaningful error handling.
- Implement structured logging.
- Include unit tests.
- Include webhook signature verification tests.
- Include tests for duplicate webhook events.
- Include API documentation.
- Include deployment instructions for Render.
- Include Meta webhook configuration instructions.

## 11. Suggested Project Structure

```text
app/
  main.py
  config.py

  api/
    webhook.py
    health.py

  services/
    whatsapp.py
    message_handler.py
    customer_service.py

  models/
    webhook.py
    customer.py

  repositories/
    customer_repository.py
    message_repository.py

  utils/
    security.py
    logging.py

tests/
  test_webhook.py
  test_whatsapp.py
  test_customers.py

requirements.txt
.env.example
README.md
```

The implementation may adjust this structure if there is a good architectural reason.

## 12. Acceptance Criteria

Phase 1 is complete only when all of the following work:

1. FastAPI application deploys successfully on Render.
2. Health endpoint returns HTTP 200.
3. Meta successfully verifies the webhook callback URL.
4. A real WhatsApp message sent to the connected test number reaches the Render backend.
5. The backend verifies the Meta signature.
6. The sender's WhatsApp number and message are extracted correctly.
7. A customer record is created or updated in Supabase.
8. The backend sends an automated WhatsApp response.
9. Duplicate webhook events do not create duplicate customer messages or processing records.
10. Errors are logged without exposing secrets.

## 13. Implementation Instructions to the AI Developer

Build Phase 1 first.

Do not attempt to implement the entire ordering, referral, and payment system in one pass.

Before writing code:

1. Inspect any existing repository and preserve existing functionality.
2. Identify existing Supabase tables and reuse or migrate them carefully.
3. Identify the existing Render deployment configuration.
4. Explain any required database migrations.
5. Confirm which Meta credentials and configuration values are needed.

After implementation:

1. Provide the complete code changes.
2. Provide updated requirements.txt.
3. Provide database migrations.
4. Provide environment variable instructions.
5. Provide GitHub deployment instructions.
6. Provide exact Meta dashboard configuration steps.
7. Provide a test procedure to verify real incoming and outgoing WhatsApp messages.

Prioritize security, reliability, idempotency, and maintainability over unnecessary complexity.