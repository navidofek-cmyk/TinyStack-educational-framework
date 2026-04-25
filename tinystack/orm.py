# ORM vrstva — přeneseno a zjednodušeno z TinyORM Pro.
# Viz tinyorm-pro pro detailní komentáře.

import sqlite3

# Registry pro relationships
_registry: dict[str, type] = {}


def _register(cls):
    _registry[cls.__name__] = cls


def _get_model(name):
    if name not in _registry:
        raise KeyError(f"Model '{name}' nenalezen. Dostupné: {list(_registry.keys())}")
    return _registry[name]


# ============================================================
# COLUMN — deskriptor
# ============================================================

TYPE_MAP = {int: "INTEGER", float: "REAL", str: "TEXT", bool: "INTEGER", bytes: "BLOB"}


class Column:
    def __init__(self, col_type, primary_key=False, nullable=True, default=None):
        self.col_type = col_type
        self.primary_key = primary_key
        self.nullable = nullable
        self.default = default
        self.name = None

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return obj._data.get(self.name)

    def __set__(self, obj, value):
        if value is not None and not isinstance(value, self.col_type):
            try:
                value = self.col_type(value)
            except (ValueError, TypeError):
                raise TypeError(f"Sloupec '{self.name}': očekává {self.col_type.__name__}")
        if value is None and not self.nullable and not self.primary_key:
            raise ValueError(f"Sloupec '{self.name}' nemůže být None")
        obj._data[self.name] = value

    @property
    def sql_type(self):
        return TYPE_MAP.get(self.col_type, "TEXT")

    @property
    def sql_definition(self):
        parts = [self.name, self.sql_type]
        if self.primary_key:
            parts.append("PRIMARY KEY AUTOINCREMENT")
        elif not self.nullable:
            parts.append("NOT NULL")
        return " ".join(parts)

    def __repr__(self):
        return f"Column({self.col_type.__name__}, name={self.name!r})"


# ============================================================
# RELATIONSHIPS
# ============================================================


class BelongsTo:
    def __init__(self, model_name, via):
        self.model_name = model_name
        self.via = via
        self.name = None

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        fk = obj._data.get(self.via)
        if fk is None:
            return None
        cache_key = f"_rel_{self.name}"
        if cache_key in obj._data:
            return obj._data[cache_key]
        session = getattr(obj, "_session", None)
        if not session:
            raise RuntimeError("Objekt není připojen k session")
        result = session.query(_get_model(self.model_name)).filter(id=fk).first()
        obj._data[cache_key] = result
        return result

    def __repr__(self):
        return f"BelongsTo({self.model_name!r}, via={self.via!r})"


class HasMany:
    def __init__(self, model_name, foreign_key):
        self.model_name = model_name
        self.foreign_key = foreign_key
        self.name = None

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        pk_col = next((n for n, c in obj._columns.items() if c.primary_key), None)
        pk_val = obj._data.get(pk_col) if pk_col else None
        if pk_val is None:
            return []
        session = getattr(obj, "_session", None)
        if not session:
            raise RuntimeError("Objekt není připojen k session")
        return session.query(_get_model(self.model_name)).filter(**{self.foreign_key: pk_val}).all()

    def __repr__(self):
        return f"HasMany({self.model_name!r})"


# ============================================================
# METACLASS + MODEL
# ============================================================


class ModelMeta(type):
    def __new__(mcs, name, bases, attrs):
        columns = {k: v for k, v in attrs.items() if isinstance(v, Column)}
        attrs["_columns"] = columns
        if "__tablename__" not in attrs:
            attrs["__tablename__"] = name.lower() + "s"
        cls = super().__new__(mcs, name, bases, attrs)
        if bases:
            _register(cls)
        return cls


class Model(metaclass=ModelMeta):
    def __init__(self, **kwargs):
        self._data = {}
        self._is_new = True
        self._session = None
        for name, col in self._columns.items():
            self._data[name] = col.default
        for key, value in kwargs.items():
            if key not in self._columns:
                raise AttributeError(f"'{type(self).__name__}' nemá sloupec '{key}'")
            setattr(self, key, value)

    def __repr__(self):
        pairs = [f"{k}={v!r}" for k, v in self._data.items() if not k.startswith("_rel_")]
        return f"{type(self).__name__}({', '.join(pairs)})"

    def __eq__(self, other):
        if not isinstance(other, type(self)):
            return False
        return {k: v for k, v in self._data.items() if not k.startswith("_rel_")} == {
            k: v for k, v in other._data.items() if not k.startswith("_rel_")
        }


# ============================================================
# QUERY BUILDER
# ============================================================


class Query:
    def __init__(self, model_cls, session):
        self._model_cls = model_cls
        self._session = session
        self._filters = []
        self._order_by = None
        self._order_desc = False
        self._limit_val = None
        self._offset_val = None

    def filter(self, **kwargs):
        OPS = {
            "eq": "=",
            "gt": ">",
            "gte": ">=",
            "lt": "<",
            "lte": "<=",
            "ne": "!=",
            "like": "LIKE",
        }
        for key, value in kwargs.items():
            parts = key.split("__", 1)
            self._filters.append(
                (parts[0], OPS.get(parts[1] if len(parts) > 1 else "eq", "="), value)
            )
        return self

    def order_by(self, column, desc=False):
        self._order_by = column
        self._order_desc = desc
        return self

    def limit(self, n):
        self._limit_val = n
        return self

    def offset(self, n):
        self._offset_val = n
        return self

    def _build_sql(self):
        sql = f"SELECT * FROM {self._model_cls.__tablename__}"
        params = []
        if self._filters:
            conditions = [f"{c} {op} ?" for c, op, _ in self._filters]
            params = [v for _, _, v in self._filters]
            sql += " WHERE " + " AND ".join(conditions)
        if self._order_by:
            sql += f" ORDER BY {self._order_by} {'DESC' if self._order_desc else 'ASC'}"
        if self._limit_val is not None:
            sql += f" LIMIT {self._limit_val}"
        elif self._offset_val is not None:
            sql += " LIMIT -1"
        if self._offset_val is not None:
            sql += f" OFFSET {self._offset_val}"
        return sql, params

    def all(self):
        sql, params = self._build_sql()
        rows = self._session.execute(sql, params)
        return [self._to_obj(row) for row in rows]

    def first(self):
        results = self.limit(1).all()
        return results[0] if results else None

    def count(self):
        sql, params = self._build_sql()
        sql = sql.replace("SELECT *", "SELECT COUNT(*)", 1)
        rows = self._session.execute(sql, params)
        return rows[0][0] if rows else 0

    def _to_obj(self, row):
        obj = object.__new__(self._model_cls)
        obj._data = {}
        for name, value in zip(self._model_cls._columns.keys(), row):
            obj._data[name] = value
        obj._is_new = False
        obj._session = self._session
        return obj


# ============================================================
# SESSION
# ============================================================


class Session:
    def __init__(self, db_path=":memory:"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()

    def create_tables(self, *models):
        for model in models:
            cols = ",\n".join(f"    {c.sql_definition}" for c in model._columns.values())
            sql = f"CREATE TABLE IF NOT EXISTS {model.__tablename__} (\n{cols}\n)"
            self.cursor.execute(sql)
        self.conn.commit()

    def add(self, obj):
        if obj._is_new:
            self._insert(obj)
        else:
            self._update(obj)

    def _insert(self, obj):
        cols = [n for n, c in obj._columns.items() if not c.primary_key]
        values = [obj._data.get(c) for c in cols]
        ph = ", ".join(["?"] * len(cols))
        self.cursor.execute(
            f"INSERT INTO {obj.__tablename__} ({', '.join(cols)}) VALUES ({ph})", values
        )
        self.conn.commit()
        pk = next((n for n, c in obj._columns.items() if c.primary_key), None)
        if pk:
            obj._data[pk] = self.cursor.lastrowid
        obj._is_new = False
        obj._session = self

    def _update(self, obj):
        cols = [n for n, c in obj._columns.items() if not c.primary_key]
        values = [obj._data.get(c) for c in cols]
        pk = next((n for n, c in obj._columns.items() if c.primary_key), None)
        set_clause = ", ".join(f"{c} = ?" for c in cols)
        self.cursor.execute(
            f"UPDATE {obj.__tablename__} SET {set_clause} WHERE {pk} = ?",
            values + [obj._data.get(pk)],
        )
        self.conn.commit()

    def delete(self, obj):
        pk = next((n for n, c in obj._columns.items() if c.primary_key), None)
        self.cursor.execute(f"DELETE FROM {obj.__tablename__} WHERE {pk} = ?", [obj._data.get(pk)])
        self.conn.commit()

    def query(self, model_cls):
        return Query(model_cls, self)

    def execute(self, sql, params=None):
        self.cursor.execute(sql, params or [])
        return self.cursor.fetchall()

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
        return False
