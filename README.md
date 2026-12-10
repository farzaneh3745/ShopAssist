# ShopAssist

An AI customer-support assistant for a fictional online shop. Customers can ask about their orders, cancel them, request returns or open support tickets in a normal chat. Gemini understands the customer and writes the replies, while Python checks every request against the shop rules before anything changes. All actions are simulated.

Course project for Deep Learning & Generative AI (Winter 2026/27).

**Status:** in development. See [PROGRESS.md](PROGRESS.md) for weekly updates and [docs/proposal.md](docs/proposal.md) for the full plan.

## Team

- Farzaneh Barzegar (team lead): customer chat and Gemini
- Lokesh Chamakuri: database and rules engine
- Sharani Ediga: staff and admin pages, testing

## Data

We use the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (CC BY-NC-SA 4.0). The data is not included in this repository. Download it from Kaggle and put the CSV files in `data/raw/`.

## Setup

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your Gemini API key.