"""数据库工具函数"""
from urllib.parse import urlparse, unquote


def urlparse_url(url: str) -> dict:
    """解析 MySQL 连接串为 aiomysql.connect 参数字典"""
    u = urlparse(url)
    return {
        "host": u.hostname or "127.0.0.1",
        "port": u.port or 3308,
        "user": unquote(u.username) if u.username else "",
        "password": unquote(u.password) if u.password else "",
        "db": u.path.lstrip("/") or "agent_db",
    }
