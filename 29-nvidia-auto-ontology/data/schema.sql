CREATE SCHEMA IF NOT EXISTS catalog; CREATE SCHEMA IF NOT EXISTS sales; CREATE SCHEMA IF NOT EXISTS billing;
CREATE TABLE catalog.products(product_id int PRIMARY KEY, sku text NOT NULL, product_name text NOT NULL, category text, roast_level text, list_price numeric(10,2));
CREATE TABLE sales.customers(customer_id int PRIMARY KEY, full_name text NOT NULL, region text, signup_date date, is_active boolean);
CREATE TABLE sales.orders(order_id int PRIMARY KEY, customer_id int REFERENCES sales.customers, order_date date, shipped_date date, order_status text, channel text,
  subtotal numeric(10,2), discount_amount numeric(10,2), tax_amount numeric(10,2), shipping_amount numeric(10,2), total numeric(10,2));
CREATE TABLE sales.order_lines(order_line_id int PRIMARY KEY, order_id int REFERENCES sales.orders, product_id int REFERENCES catalog.products, quantity int, unit_price numeric(10,2), line_total numeric(10,2));
CREATE TABLE billing.subscriptions(subscription_id int PRIMARY KEY, customer_id int REFERENCES sales.customers, plan_name text, subscription_status text, started_on date, paused_on date, cancelled_on date);
CREATE TABLE billing.refunds(refund_id int PRIMARY KEY, order_id int REFERENCES sales.orders, refund_amount numeric(10,2), refunded_on date, reason text);
