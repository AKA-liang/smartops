import mysql, { Pool } from "mysql2/promise";

const globalForChanmama = globalThis as unknown as { _chanmamaPool: Pool };

export const chanmamaPool =
  globalForChanmama._chanmamaPool ??
  mysql.createPool({
    uri: process.env.CHANMAMA_DATABASE_URL || "mysql://root:root_pass@127.0.0.1:3307/chanmama",
    waitForConnections: true,
    connectionLimit: 5,
    charset: "utf8mb4",
    timezone: "+08:00",
    dateStrings: true,
  });

if (process.env.NODE_ENV !== "production") globalForChanmama._chanmamaPool = chanmamaPool;
