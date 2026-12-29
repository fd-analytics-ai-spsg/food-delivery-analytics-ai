import datetime as dt
import pandas as pd

import streamlit as st
from google.cloud import bigquery


from ai.config import PROJECT_ID
D = f"{PROJECT_ID}.fd_marts"
FILTERS = """order_date BETWEEN @start AND @end
  AND (IFNULL(ARRAY_LENGTH(@cities), 0) = 0 OR city IN UNNEST(@cities))"""
CUISINE = "AND (IFNULL(ARRAY_LENGTH(@cuisines), 0) = 0 OR main_cuisine IN UNNEST(@cuisines))"


@st.cache_data(ttl=3600, show_spinner=False)
def run(_bq, sql, start=None, end=None, cities=(), cuisines=()):
    params = [bigquery.ArrayQueryParameter("cities", "STRING", list(cities)),
              bigquery.ArrayQueryParameter("cuisines", "STRING", list(cuisines))]
    if start:
        params += [bigquery.ScalarQueryParameter("start", "DATE", start),
                   bigquery.ScalarQueryParameter("end", "DATE", end)]
    config = bigquery.QueryJobConfig(query_parameters=params,
                                     maximum_bytes_billed=1_000_000_000)
    return _bq.query(sql, job_config=config).to_dataframe()

def lookup(_bq, sql, rid=None, name=None, city=None, start=None, end=None):
    params = []
    if rid is not None:
        params.append(bigquery.ScalarQueryParameter("rid", "INT64", rid))
    if name is not None:
        params.append(bigquery.ScalarQueryParameter("name", "STRING", name))
    if city is not None:
        params.append(bigquery.ScalarQueryParameter("city", "STRING", city))
    if start is not None:
        params += [bigquery.ScalarQueryParameter("start", "DATE", start),
                   bigquery.ScalarQueryParameter("end", "DATE", end)]
    config = bigquery.QueryJobConfig(query_parameters=params,
                                     maximum_bytes_billed=1_000_000_000)
    return _bq.query(sql, job_config=config).to_dataframe()

def restaurant_view(bq, dates):
    st.divider()
    st.subheader("Restaurant view")
    name = st.text_input("Find a restaurant by name")
    if not name:
        return
    found = lookup(bq, f"""
        SELECT restaurant_id, restaurant_name, area, city
        FROM `{D}.dim_restaurants`
        WHERE LOWER(restaurant_name) LIKE CONCAT('%', LOWER(@name), '%')
        ORDER BY restaurant_name, city LIMIT 50""", name=name)
    if found.empty:
        st.info("No restaurant found with that name.")
        return
    labels = [f"{r.restaurant_name} ({r.area or '-'}, {r.city})"
              for r in found.itertuples()]
    i = st.selectbox("Outlet", range(len(found)), format_func=lambda n: labels[n])
    rid, city = int(found.restaurant_id[i]), found.city[i]


    # This restaurant next to the average restaurant in its city
    cards = lookup(bq, f"""
        WITH monthly AS (
            SELECT IF(restaurant_id = @rid, 'This restaurant', 'City average') AS who,
                   CAST(SAFE_DIVIDE(SUM(total_gmv), COUNT(DISTINCT restaurant_id)) AS FLOAT64) AS gmv,
                   CAST(SAFE_DIVIDE(SUM(total_gmv), SUM(delivered_orders)) AS FLOAT64) AS aov,
                   SAFE_DIVIDE(SUM(cancelled_orders), SUM(total_orders)) AS cancellation_rate,
                   SAFE_DIVIDE(SUM(on_time_orders), SUM(delivered_orders)) AS on_time
            FROM `{D}.mart_restaurant_monthly`
            WHERE city = @city
              AND month_start BETWEEN DATE_TRUNC(@start, MONTH) AND DATE_TRUNC(@end, MONTH)
            GROUP BY who
        ), ratings AS (
            SELECT IF(restaurant_id = @rid, 'This restaurant', 'City average') AS who,
                   AVG(customer_rating) AS avg_rating
            FROM `{D}.fct_orders`
            WHERE city = @city AND is_delivered
              AND order_date BETWEEN DATE_TRUNC(@start, MONTH) AND LAST_DAY(@end, MONTH)
            GROUP BY who
        )
        SELECT monthly.*, ratings.avg_rating
        FROM monthly LEFT JOIN ratings USING (who)""", rid=rid, city=city, start=dates[0], end=dates[1])
    st.caption("Restaurant comparison uses complete selected calendar months.")
    formats = {"gmv": "{:,.0f}", "aov": "{:,.0f}", "cancellation_rate": "{:.1%}",
               "on_time": "{:.1%}", "avg_rating": "{:.2f}"}
    for col, pattern in formats.items():
        cards[col] = cards[col].map(lambda x: "-" if pd.isna(x) else pattern.format(x))
    st.dataframe(cards.set_index("who").T.rename(index={
        "gmv": "GMV (₹)", "aov": "Average order value (₹)",
        "cancellation_rate": "Cancellation rate", "on_time": "On time (45 min)",
        "avg_rating": "Average rating"}))


    left, right = st.columns(2)
    with left:
        st.caption("Top 5 dishes (all time, delivered orders)")
        top = lookup(bq, f"""
            SELECT food_name AS dish, SUM(total_quantity_sold) AS units_sold,
                   CAST(SUM(total_item_revenue) AS FLOAT64) AS sales_inr
            FROM `{D}.mart_item_sales` WHERE restaurant_id = @rid
            GROUP BY food_id, food_name
            ORDER BY units_sold DESC LIMIT 5""", rid=rid)
        st.dataframe(top, hide_index=True)
    with right:
        st.caption("Latest reviews (most restaurants have only 1-3)")
        try:
            reviews = lookup(bq, f"""
                SELECT review_date, rating, review_text, sentiment, topic
                FROM `{D}.mart_review_insights` WHERE restaurant_id = @rid
                ORDER BY review_date DESC LIMIT 10""", rid=rid)
            st.dataframe(reviews, hide_index=True)
        except Exception:
            st.info("Review insights table is not available yet.")



def render(bq):
    cities = run(bq, f"SELECT DISTINCT city FROM `{D}.dim_restaurants` "
                     "WHERE city IS NOT NULL ORDER BY city").city.tolist()
    cuisines = run(bq, f"SELECT DISTINCT main_cuisine FROM `{D}.dim_restaurants` "
                       "WHERE main_cuisine IS NOT NULL "
                       "AND main_cuisine != '8:15 To 11:30 Pm' "
                       "ORDER BY 1").main_cuisine.tolist()


    c1, c2, c3 = st.columns(3)
    dates = c1.date_input("Dates", (dt.date(2024, 1, 1), dt.date(2026, 12, 31)))
    pick_cities = tuple(c2.multiselect("City", cities))
    pick_cuisines = tuple(c3.multiselect("Cuisine (sales only)", cuisines))
    if len(dates) != 2:
        st.stop()
    f = dict(start=dates[0], end=dates[1], cities=pick_cities, cuisines=pick_cuisines)


     # Previous period: the same number of days, just before the chosen dates
    days = (dates[1] - dates[0]).days + 1
    p = dict(f, start=dates[0] - dt.timedelta(days=days),
             end=dates[0] - dt.timedelta(days=1))


    def kpis(x):
        s = run(bq, f"""
            SELECT SUM(gmv) AS gmv, SUM(delivered_orders) AS delivered,
                   SAFE_DIVIDE(SUM(gmv), SUM(delivered_orders)) AS aov,
                   SAFE_DIVIDE(SUM(discount), SUM(subtotal)) AS discount_rate
            FROM `{D}.mart_daily_gmv` WHERE {FILTERS} {CUISINE}""", **x)
        c = run(bq, f"""
            SELECT SAFE_DIVIDE(SUM(cancelled_orders), SUM(orders)) AS rate
            FROM `{D}.mart_cancellations` WHERE {FILTERS}""", **x)
        t = run(bq, f"""
            SELECT SAFE_DIVIDE(SUM(on_time_orders), SUM(delivered_orders)) AS on_time
            FROM `{D}.mart_delivery_sla` WHERE {FILTERS}""", **x)
        out = dict(gmv=s.gmv[0], delivered=s.delivered[0], aov=s.aov[0],
                   discount=s.discount_rate[0], cancel=c.rate[0], on_time=t.on_time[0])
        return {k: (None if pd.isna(v) else v) for k, v in out.items()}


    now, before = kpis(f), kpis(p)


    def change(key, points=False):
        a, b = now[key], before[key]
        if a is None or b is None or (not points and not b):
            return None                   # nothing earlier to compare with
        if points:                        # rates: change in percentage points
            return f"{(a - b) * 100:+.1f} pts"
        return f"{(a - b) / b:+.1%}"


    k = st.columns(6)
    k[0].metric("GMV (₹)", f"{now['gmv'] or 0:,.0f}", change("gmv"))
    k[1].metric("Delivered orders", f"{now['delivered'] or 0:,.0f}", change("delivered"))
    k[2].metric("Average order value (₹)", f"{now['aov'] or 0:,.0f}", change("aov"))
    k[3].metric("Discount rate", f"{now['discount'] or 0:.1%}",
                change("discount", True), delta_color="off")
    k[4].metric("Cancellation rate", f"{now['cancel'] or 0:.1%}",
                change("cancel", True), delta_color="inverse")
    k[5].metric("On time (45 min)", f"{now['on_time'] or 0:.1%}", change("on_time", True))
    st.caption("Arrows compare with the same number of days just before the chosen dates.")

    st.subheader("Sales by month")
    trend = run(bq, f"""
        SELECT DATE_TRUNC(order_date, MONTH) AS month, CAST(SUM(gmv) AS FLOAT64) AS gmv
        FROM `{D}.mart_daily_gmv` WHERE {FILTERS} {CUISINE}
        GROUP BY month ORDER BY month""", **f)
    st.line_chart(trend, x="month", y="gmv")

    st.subheader("When customers order")
    left, right = st.columns(2)
    with left:
        st.caption("Orders by hour of day")
        by_hour = run(bq, f"""
            SELECT order_hour, SUM(orders) AS orders
            FROM `{D}.mart_cancellations` WHERE {FILTERS}
            GROUP BY order_hour ORDER BY order_hour""", **f)
        st.bar_chart(by_hour, x="order_hour", y="orders")
    with right:
        st.caption("Orders by day of week")
        by_day = run(bq, f"""
            SELECT FORMAT_DATE('%u %a', order_date) AS weekday, SUM(orders) AS orders
            FROM `{D}.mart_daily_gmv` WHERE {FILTERS} {CUISINE}
            GROUP BY weekday ORDER BY weekday""", **f)
        st.bar_chart(by_day, x="weekday", y="orders")

    st.subheader("Discount rate by cuisine (top 10 cuisines by sales)")
    disc = run(bq, f"""
        SELECT main_cuisine,
               CAST(SAFE_DIVIDE(SUM(discount), SUM(subtotal)) AS FLOAT64) AS discount_rate
        FROM `{D}.mart_daily_gmv` WHERE {FILTERS} {CUISINE}
        GROUP BY main_cuisine ORDER BY SUM(gmv) DESC LIMIT 10""", **f)
    st.bar_chart(disc, x="main_cuisine", y="discount_rate")


    left, right = st.columns(2)
    with left:
        st.subheader("Cancellation rate by hour")
        hours = run(bq, f"""
            SELECT order_hour,
                   SAFE_DIVIDE(SUM(cancelled_orders), SUM(orders)) AS cancellation_rate
            FROM `{D}.mart_cancellations` WHERE {FILTERS}
            GROUP BY order_hour ORDER BY order_hour""", **f)
        st.bar_chart(hours, x="order_hour", y="cancellation_rate")
    with right:
        st.subheader("Delivery time, top 10 cities (minutes)")
        times = run(bq, f"""
            SELECT city,
                   APPROX_QUANTILES(delivery_time_min, 100)[OFFSET(50)] AS median_min,
                   APPROX_QUANTILES(delivery_time_min, 100)[OFFSET(90)] AS p90_min
            FROM `{D}.fct_orders` WHERE is_delivered AND {FILTERS}
            GROUP BY city ORDER BY COUNT(*) DESC LIMIT 10""", **f)
        st.bar_chart(times, x="city", y=["median_min", "p90_min"], stack=False)

    left, right = st.columns(2)
    with left:
        st.subheader("Customers ordering again (all cohorts)")
        cohorts = run(bq, f"""
            SELECT months_since_first,
                   SAFE_DIVIDE(SUM(active_users), SUM(cohort_users)) AS retention
            FROM `{D}.mart_user_cohorts`
            GROUP BY months_since_first ORDER BY months_since_first""")
        st.line_chart(cohorts, x="months_since_first", y="retention")
    with right:
        st.subheader("Review mood by topic")
        try:
            mood = run(bq, f"""
                SELECT topic, sentiment, COUNT(*) AS reviews
                FROM `{D}.mart_review_insights`
                WHERE is_tagged
                  AND review_date BETWEEN @start AND @end
                  AND (IFNULL(ARRAY_LENGTH(@cities), 0) = 0 OR city IN UNNEST(@cities))
                GROUP BY topic, sentiment""", **f)
            if len(mood):
                st.bar_chart(mood.pivot(index="topic", columns="sentiment",
                                        values="reviews").fillna(0))
        except Exception:
            st.info("Review insights table is not available yet.")
    restaurant_view(bq, dates)