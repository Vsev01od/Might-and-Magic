import logging

from django.db import DatabaseError, connection

logger = logging.getLogger(__name__)


def database_available() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except DatabaseError:
        logger.exception("Ошибка проверки соединения с базой данных")
        return False
