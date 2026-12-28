# Data dictionary

The tables the website and the Ask view read: everything in `fd_marts`, plus the AI tables in `fd_ai`. For how each raw column is cleaned in staging, see [column_names.md](column_names.md). For how every number is calculated, see [metric_definitions.md](metric_definitions.md).

**Read this first**

- All data is **simulated**: the restaurants, dishes and menus are real Swiggy listings; the customers, orders, order items and reviews are generated.
- Money is in **Indian rupees (INR)**. Times are **India time**, not converted.
- Orders run from **2024-01-01 to 2026-06-30**.
- Row counts are from the build on Dec 3, 2026.

## How the tables connect

| From | Column | To | Notes |
|---|---|---|---|
| `fct_orders` | `user_id` | `dim_users.user_id` | Every order's customer exists |
| `fct_orders` | `restaurant_id` | `dim_restaurants.restaurant_id` | Every order's restaurant exists |
| `fct_orders` | `order_date` | `dim_date.date_day` | For day names and weekends |
| `dim_menu_items` | `restaurant_id` | `dim_restaurants.restaurant_id` | Every dish has its restaurant |
| `mart_review_insights` | `order_id` | `fct_orders.order_id` | Reviews link to orders by order ID only: a review's own customer, restaurant and date don't match its order |
| `fd_ai` tables | `review_id` | `mart_review_insights.review_id` | AI tags and predictions per review |

Order items are not linked to `dim_menu_items`: 92% of ordered dishes aren't on that restaurant's menu.

## Five rules

1. **GMV counts delivered orders only:** `SUM(sales_amount)` where `is_delivered`.
2. **Add up first, then divide.** Summary rows hold counts and sums, so a rate across rows is a ratio of sums, e.g. `SUM(gmv) / SUM(delivered_orders)`. Never average the rate columns.
3. **Medians can't be combined across rows.** For a median over a month, a city or the whole period, use `APPROX_QUANTILES(delivery_time_min, 100)[OFFSET(50)]` on `fct_orders`.
4. **Filter `fct_orders` on `order_date`.** It's partitioned by month, so a date filter keeps queries small and cheap.
5. **Show customers only in groups,** never rows about individual customers.

## Fact table

### fct_orders

One row per order. 10,000,000 rows. Key: `order_id`. Partitioned by month on `order_date`; clustered by `city`, `order_status` and `restaurant_id`.

| Column | Type | Description |
|---|---|---|
| `order_id` | INT64 | Unique order ID |
| `order_datetime` | DATETIME | When the order was placed, India time |
| `order_date` | DATE | Order date, India time. Filter on it to keep queries small |
| `order_hour` | INT64 | Hour of day the order was placed, 0 to 23 |
| `user_id` | INT64 | Customer ID. Joins `dim_users` |
| `restaurant_id` | INT64 | Restaurant ID. Joins `dim_restaurants` |
| `area` | STRING | Area within the city, e.g. Ameerpet. Empty when the address has no area |
| `city` | STRING | Restaurant city, e.g. Hyderabad (551 cities) |
| `cuisines` | STRING | The restaurant's cuisines as a comma-separated list, e.g. `Sweets,Desserts`. Empty for the 99 restaurants with no cuisine |
| `main_cuisine` | STRING | First cuisine in the list. Use it to group by cuisine |
| `items_count` | INT64 | Number of item lines in the order |
| `sales_qty` | INT64 | Total units in the order |
| `subtotal` | NUMERIC | Food value before discount (INR) |
| `discount` | NUMERIC | Discount given (INR) |
| `delivery_fee` | NUMERIC | Delivery charge (INR) |
| `gst` | NUMERIC | Tax: 5% of subtotal, rounded to whole rupees (INR) |
| `sales_amount` | NUMERIC | What the customer paid: subtotal − discount + delivery_fee + gst (INR) |
| `payment_method` | STRING | UPI, Card, Wallet, COD (cash on delivery) or NetBanking |
| `order_status` | STRING | `delivered`, `cancelled` or `refunded` |
| `is_delivered` | BOOL | TRUE when `order_status = 'delivered'`. Use it for GMV, average order value and delivery metrics |
| `customer_rating` | FLOAT64 | The customer's 1–5 rating. Only some delivered orders have one |
| `delivery_time_min` | INT64 | Minutes from order to delivery. Delivered orders only |
| `is_on_time` | BOOL | TRUE when a delivered order arrived within 45 minutes. Empty for cancelled and refunded orders |

## Dimensions

### dim_users

One row per customer. 100,000 rows. Key: `user_id`. Simulated profiles with no names or contact details.

| Column | Type | Description |
|---|---|---|
| `user_id` | INT64 | Customer ID |
| `age` | INT64 | Age in years (18 to 33 in this data) |
| `age_group` | STRING | `Under 25` or `25-34` (the older groups have no customers) |
| `gender` | STRING | Male or Female |
| `marital_status` | STRING | Single, Married or Prefer not to say |
| `occupation` | STRING | Student, Employee, Self Employed or House wife |
| `monthly_income` | STRING | No Income, Below Rs.10000, 10001 to 25000, 25001 to 50000, More than 50000 |
| `education` | STRING | Graduate, Post Graduate, Ph.D, School or Uneducated |
| `family_size` | INT64 | People in the household (1 to 6) |

### dim_restaurants

One row per restaurant. 148,541 rows. Key: `restaurant_id`. Real Swiggy listings. Names repeat across the outlets of a chain, so show area and city with the name.

| Column | Type | Description |
|---|---|---|
| `restaurant_id` | INT64 | Restaurant ID |
| `restaurant_name` | STRING | Restaurant name. Empty for 86 restaurants |
| `area` | STRING | Area within the city |
| `city` | STRING | City (551 cities) |
| `rating` | FLOAT64 | Average Swiggy rating, 1 to 5. Empty when there were too few ratings |
| `rating_count` | INT64 | Number of ratings: `50+ ratings` becomes 50, `1K+ ratings` becomes 1000. Empty for `Too Few Ratings` |
| `cost_for_two` | NUMERIC | Approximate cost for two people (INR) |
| `cuisines` | STRING | Cuisines as a comma-separated list. Empty for 99 restaurants |
| `main_cuisine` | STRING | First cuisine in the list |

### dim_menu_items

One row per dish on a restaurant's menu. 1,060,214 rows from 12,013 restaurants (most restaurants have no menu in the data). Key: `menu_item_id`. These are menu prices, not sales.

| Column | Type | Description |
|---|---|---|
| `menu_item_id` | STRING | `restaurant_id` and `food_id` joined by a dash |
| `restaurant_id` | INT64 | Restaurant ID. Joins `dim_restaurants` |
| `food_id` | STRING | Dish ID, e.g. `fd45084` |
| `food_name` | STRING | Dish name |
| `is_veg` | BOOL | TRUE for vegetarian dishes |
| `price` | NUMERIC | Menu price (INR). If the menu listed a dish twice with different prices, the lower one |
| `cuisines` | STRING | The restaurant's cuisines as listed in the menu file |

### dim_date

One row per calendar day. 1,096 rows (2024-01-01 to 2026-12-31). Key: `date_day`.

| Column | Type | Description |
|---|---|---|
| `date_day` | DATE | The date |
| `year` | INT64 | Year, e.g. 2025 |
| `month` | INT64 | Month number, 1 to 12 |
| `year_month` | STRING | Year and month, e.g. `2025-03` |
| `day_name` | STRING | Monday to Sunday |
| `is_weekend` | BOOL | TRUE on Saturday and Sunday |

## Summary tables

Summary tables store counts and sums, so their rows can be added up. Rate columns (`aov`, `on_time_rate`, `cancellation_rate`, `refund_rate`, `retention_rate`) are for a single row only.

### mart_daily_gmv

Sales per day, city and main cuisine. 2,370,012 rows. Money columns count delivered orders only.

| Column | Type | Description |
|---|---|---|
| `order_date` | DATE | Order date |
| `city` | STRING | Restaurant city |
| `main_cuisine` | STRING | Main cuisine. Empty for the 99 restaurants with no cuisine |
| `orders` | INT64 | All orders, whatever their status |
| `delivered_orders` | INT64 | Delivered orders |
| `gmv` | NUMERIC | `SUM(sales_amount)` of delivered orders (INR) |
| `net_food_sales` | NUMERIC | Subtotal − discount of delivered orders (INR) |
| `items_sold` | INT64 | Units in delivered orders |
| `discount` | NUMERIC | Discounts on delivered orders (INR) |
| `subtotal` | NUMERIC | Food value before discount of delivered orders (INR) |
| `aov` | NUMERIC | Average order value for this row only. Across rows: `SUM(gmv) / SUM(delivered_orders)` |

### mart_delivery_sla

Delivery times per day and city, delivered orders only. 419,529 rows.

| Column | Type | Description |
|---|---|---|
| `order_date` | DATE | Order date |
| `city` | STRING | Restaurant city |
| `delivered_orders` | INT64 | Delivered orders |
| `median_delivery_min` | INT64 | Median delivery time for this day and city, in minutes (approximate) |
| `p90_delivery_min` | INT64 | 90% of this row's orders arrived within this many minutes (approximate) |
| `on_time_orders` | INT64 | Orders delivered within 45 minutes |
| `on_time_rate` | FLOAT64 | `on_time_orders / delivered_orders` for this row only |

### mart_cancellations

Orders, cancellations and refunds per day, city and hour of day. 2,316,182 rows.

| Column | Type | Description |
|---|---|---|
| `order_date` | DATE | Order date |
| `city` | STRING | Restaurant city |
| `order_hour` | INT64 | Hour of day, 0 to 23 |
| `orders` | INT64 | All orders, whatever their status |
| `cancelled_orders` | INT64 | Cancelled orders |
| `refunded_orders` | INT64 | Refunded orders |
| `cancellation_rate` | FLOAT64 | `cancelled_orders / orders` for this row only |
| `refund_rate` | FLOAT64 | `refunded_orders / orders` for this row only |

### mart_user_cohorts

Customers grouped by the month of their first delivered order (their cohort), and how many order again in later months. 464 rows: 30 cohorts and 99,963 customers.

| Column | Type | Description |
|---|---|---|
| `cohort_month` | DATE | Month of the customers' first delivered order (first day of the month) |
| `months_since_first` | INT64 | Months since the cohort month; 0 is the cohort month itself |
| `active_users` | INT64 | Customers from this cohort with a delivered order in that month |
| `cohort_users` | INT64 | Customers in the cohort |
| `retention_rate` | FLOAT64 | `active_users / cohort_users`. Month 0 is always 1 (100%). Across rows: `SUM(active_users) / SUM(cohort_users)` |

## Restaurant, dish and review tables (Phil)

These follow Implementation Plan 2.4. Phil, please check the columns against the built tables and add the row counts.

### mart_restaurant_monthly

One row per restaurant per month. Rows: _to add_.

| Column | Description |
|---|---|
| `restaurant_id`, `order_month` | Restaurant and month (first day of the month) |
| `restaurant_name`, `area`, `city`, `main_cuisine` | Restaurant details |
| `orders`, `delivered_orders`, `cancelled_orders` | Order counts |
| `gmv` | `SUM(sales_amount)` of delivered orders (INR) |
| `delivery_minutes`, `on_time_orders` | Sum of delivery minutes and on-time orders (delivered orders) |
| `rating_sum`, `rated_orders` | Sum and count of customer ratings |

Rates come from the sums: average order value = `gmv / delivered_orders`; average delivery time = `delivery_minutes / delivered_orders`; cancellation rate = `cancelled_orders / orders`; average rating = `rating_sum / rated_orders`.

### mart_item_sales

One row per restaurant and dish, delivered orders, whole period. Rows: _to add_.

| Column | Description |
|---|---|
| `restaurant_id`, `food_id` | Restaurant and dish |
| `restaurant_name`, `area`, `city`, `food_name`, `is_veg` | Details |
| `orders` | Orders that included the dish |
| `units_sold` | Units sold. Use it for "top-selling" |
| `item_sales` | Line amounts before order discounts, delivery fee and GST (INR), so it won't add up to GMV |

### mart_review_insights

One row per review, with its AI tags. Rows: _to add_ (300,000 reviews in the data).

| Column | Description |
|---|---|
| `review_id`, `review_date`, `order_id` | The review, its date and its order |
| `user_id`, `restaurant_id`, `restaurant_name`, `city`, `main_cuisine` | Taken from the order, not from the review |
| `rating`, `rating_label` | 1–5 stars; 1–2 negative, 3 neutral, 4–5 positive |
| `review_text` | The comment (294 distinct texts in the data) |
| `sentiment`, `topic`, `is_tagged` | Gemini's sentiment and topic, and whether the review was tagged |
| `model_sentiment` | Our NLP model's prediction |
| `delivery_time_min`, `is_on_time` | From the order |

## AI tables (fd_ai)

| Table | Owner | One row is | Main columns |
|---|---|---|---|
| `review_tags` | Phil | One tagged review (300,000 rows) | `review_id` (INT64, from staging), `sentiment`, `topic`, `model`, `tagged_at` |
| `review_text_tags` | Phil | One of 294 unique cleaned review texts | `review_text`, `sentiment`, `topic`, `model`, `tagged_at` |
| `nlp_predictions` | Gouri | One review | `review_id`, `predicted_label`, `model_name` |
| `hand_labels` | Phil (labelled by all 4) | One of the 294 review texts | `text_id`, `comment`, `reviews` (how many reviews use the text), `labeller`, `sentiment`, `topic`, `notes` |
| `review_text_embeddings` | Phil | One distinct review text | `review_text`, `embedding`, `status` |

Owners, please correct any column that changed during the build.

### Ask integration schema reconciliation

The current dbt source for `mart_restaurant_monthly` uses
`month_start`, `total_orders`, `total_gmv`, `average_customer_rating`,
`average_delivery_time_min` and `on_time_delivery_rate` (not
`order_month`, `orders`, `gmv`, `rating_sum` or `delivery_minutes`).
Use sums for additive metrics, and the order fact for exact multi-month delivery
and rating averages. The original descriptive rows above describe the intended
business metrics, not necessarily their physical column names.

The current `mart_item_sales` model has grain restaurant × dish × month and
uses `month_start`, `total_orders`, `total_quantity_sold`,
`total_item_revenue` and `average_selling_price`. Aggregate quantity/revenue
across months when ranking dishes across the entire period.

`mart_review_insights` uses the order's restaurant and customer context, plus
the original review date, Gemini tags and independent NLP sentiment. This model
also includes `order_date`, `gemini_model`, `tagged_at` and `nlp_model_name`.

`mart_review_search_embeddings` is one vector per distinct cleaned review
text, built from `fd_ai.review_text_embeddings_compact`. The compact source
contains review_text, embedding (768 FLOAT64 values), model, embedded_at and
source (legacy or generated). It reuses valid original vectors from
`fd_ai.review_embeddings` and fills only uncovered unique texts; the original
per-review table is unchanged. The live audit showed 9,350 legacy embedded
review IDs but only one distinct text, so 293 additional distinct embeddings
are required. The website
uses this compact table with BigQuery vector search and retrieves one source
review per distinct text within the requested scope.
