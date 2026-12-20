import aiomysql, asyncio, os

async def main():
    # Connect to local mysql-readonly to create tables
    pool = await aiomysql.create_pool(
        host="127.0.0.1", port=3307,
        user=os.environ.get("LOCAL_CACHE_DB_USER", "root"),
        password=os.environ.get("LOCAL_CACHE_DB_PASS", "root_pass"),
        db="ecommerce", charset="utf8mb4",
        minsize=1, maxsize=2, autocommit=True,
    )
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            # Drop old products table
            await cur.execute("DROP TABLE IF EXISTS products")
            await cur.execute("DROP VIEW IF EXISTS v_product_safe")
            print("Old tables dropped")

            # Create seller_snapshot - mirrors cloud regimental_activity_seller
            await cur.execute("""
                CREATE TABLE seller_snapshot (
                    id BIGINT PRIMARY KEY,
                    product_id VARCHAR(128),
                    product_name VARCHAR(512),
                    sub_product_name VARCHAR(512),
                    category_name VARCHAR(128),
                    shop_name VARCHAR(256),
                    shop_id BIGINT,
                    product_online TINYINT DEFAULT 0,
                    deleted TINYINT DEFAULT 0,
                    product_price BIGINT,
                    highest_price BIGINT,
                    lowest_price BIGINT,
                    cos_fee BIGINT,
                    product_stock_num INT,
                    commission_rate VARCHAR(32),
                    common_commission_rate VARCHAR(32),
                    service_rate VARCHAR(32),
                    sales INT,
                    payment_num INT,
                    payment_amount BIGINT,
                    settlement_num INT,
                    settlement_amount BIGINT,
                    dsr VARCHAR(32),
                    logistics_info VARCHAR(512),
                    product_img VARCHAR(1024),
                    activity_name VARCHAR(256),
                    free_sample TINYINT DEFAULT 0,
                    free_sample_condition VARCHAR(256),
                    data_from VARCHAR(32),
                    update_time DATETIME,
                    create_time DATETIME,
                    synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_update_time (update_time),
                    INDEX idx_product_online (product_online),
                    INDEX idx_deleted (deleted)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            print("seller_snapshot created")

            # Create detail_snapshot
            await cur.execute("""
                CREATE TABLE detail_snapshot (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    product_id VARCHAR(128) NOT NULL,
                    base_info JSON,
                    shop_info JSON,
                    brand_info JSON,
                    comment_info JSON,
                    promotion_info JSON,
                    coupon_info JSON,
                    presell_info JSON,
                    rights_info JSON,
                    logistics_info JSON,
                    month_sale_data JSON,
                    update_time DATETIME,
                    synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    UNIQUE KEY uk_product_id (product_id),
                    INDEX idx_update_time (update_time)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            print("detail_snapshot created")

            # Create sku_snapshot
            await cur.execute("""
                CREATE TABLE sku_snapshot (
                    id BIGINT PRIMARY KEY AUTO_INCREMENT,
                    seller_id BIGINT NOT NULL,
                    product_id VARCHAR(128),
                    sku JSON,
                    price BIGINT,
                    stock INT,
                    status TINYINT DEFAULT 1,
                    update_time DATETIME,
                    synced_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_seller_id (seller_id),
                    INDEX idx_product_id (product_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            print("sku_snapshot created")

            # Create read-only user
            await cur.execute("DROP USER IF EXISTS 'agent_readonly'@'%'")
            await cur.execute("CREATE USER 'agent_readonly'@'%' IDENTIFIED BY 'readonly_pass'")
            await cur.execute("GRANT SELECT ON ecommerce.seller_snapshot TO 'agent_readonly'@'%'")
            await cur.execute("GRANT SELECT ON ecommerce.detail_snapshot TO 'agent_readonly'@'%'")
            await cur.execute("GRANT SELECT ON ecommerce.sku_snapshot TO 'agent_readonly'@'%'")
            await cur.execute("FLUSH PRIVILEGES")
            print("readonly user created")

    pool.close()
    await pool.wait_closed()
    print("Done!")

asyncio.run(main())
