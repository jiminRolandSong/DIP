-- Synthetic inventory, checkout and payment. No customer data or scheduled load.
CREATE ROLE shopper NOLOGIN;
CREATE TABLE product(id integer PRIMARY KEY, stock integer NOT NULL CHECK(stock>=0), cents integer NOT NULL);
INSERT INTO product SELECT n,100,1000+n*125 FROM generate_series(1,20) n;
CREATE TABLE orders(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, product_id integer REFERENCES product);
CREATE TABLE payment(order_id bigint PRIMARY KEY REFERENCES orders, cents integer NOT NULL);
CREATE FUNCTION place_order() RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE sku integer; price integer; receipt bigint;
BEGIN
 SELECT id,cents INTO STRICT sku,price FROM product WHERE stock>0 ORDER BY stock DESC,id LIMIT 1 FOR UPDATE;
 UPDATE product SET stock=stock-1 WHERE id=sku;
 INSERT INTO orders(product_id) VALUES(sku) RETURNING id INTO receipt;
 INSERT INTO payment VALUES(receipt,price);
 RETURN receipt;
END $$;
REVOKE ALL ON FUNCTION place_order() FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO shopper;
GRANT SELECT, UPDATE(stock) ON product TO shopper;
GRANT INSERT, SELECT(id) ON orders TO shopper;
GRANT INSERT ON payment TO shopper;
GRANT EXECUTE ON FUNCTION place_order() TO shopper;
SET ROLE shopper;
SELECT place_order();
