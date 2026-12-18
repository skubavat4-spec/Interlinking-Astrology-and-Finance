import pymysql

pymysql.install_as_MySQLdb()

from django.db.backends.mysql.features import DatabaseFeatures  # noqa: E402


@property
def _compatible_min_mysql_version(self):
    if self.connection.mysql_is_mariadb:
        return (10, 11)
    if 'tidb' in self.connection.mysql_server_info.lower():
        return (8, 0)
    return (8, 4)


DatabaseFeatures.minimum_database_version = _compatible_min_mysql_version
