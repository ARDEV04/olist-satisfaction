# Data

The raw CSVs are **not** committed: the dataset is licensed CC BY-NC-SA 4.0 and is large.

1. Download *Brazilian E-Commerce Public Dataset by Olist* from
   <https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce> (free Kaggle account).
2. Unzip the eight files into `data/raw/` (the names must match exactly):

```
olist_customers_dataset.csv
olist_sellers_dataset.csv
olist_products_dataset.csv
product_category_name_translation.csv
olist_orders_dataset.csv
olist_order_items_dataset.csv
olist_order_payments_dataset.csv
olist_order_reviews_dataset.csv
```

(`olist_geolocation_dataset.csv` is not used.)

3. Run `python -m olist.pipeline all`.

The loader checks the official row counts (e.g. 99,441 orders) and refuses to run on a truncated or
edited download. Use `--lenient` to skip only that check.
