import os
from datetime import date

from dotenv import load_dotenv
from sqlalchemy import (
    Boolean,
    Date,
    String,
    URL,
    create_engine,
    func,
    select,
    text,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    sessionmaker,
)


# 1. Загружаем настройки из файла .env
load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_SCHEMA = os.getenv("DB_SCHEMA", "public")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")

if not DB_USER or DB_PASSWORD is None:
    raise RuntimeError("Укажите DB_USER и DB_PASSWORD в файле .env")


# 2. Создаём подключение к PostgreSQL
connection_url = URL.create(
    drivername="postgresql+psycopg",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME,
) 

engine = create_engine(
    connection_url,
    connect_args={
        "options": f"-c search_path={DB_SCHEMA}"
    },
    echo=True,  # Показывает SQL-запросы, которые генерирует ORM
    pool_pre_ping=True,
)


# 3. Базовый класс для ORM-моделей
class Base(DeclarativeBase):
    pass


# 4. Описываем существующую таблицу users
class User(Base):
    __tablename__ = "users" # postgresql
    __table_args__ = {"schema": DB_SCHEMA} #public.users;

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String)
    last_name: Mapped[str] = mapped_column(String)
    email: Mapped[str] = mapped_column(String)
    country: Mapped[str] = mapped_column(String)
    city: Mapped[str] = mapped_column(String)
    created_at: Mapped[date] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean)


def synchronize_id_sequence():
    """
    Синхронизирует генератор id с максимальным id в таблице.
    Для  локального примера помогает, если в таблице
    уже были записи до настройки IDENTITY.

    Последовательностью
    должен управлять PostgreSQL.
    """
    with engine.begin() as connection:
        max_id = connection.scalar(
            select(func.max(User.id))
        )

        sequence_name = connection.scalar(
            text(
                "SELECT pg_get_serial_sequence(:table_name, 'id')"
            ),
            {"table_name": f"{DB_SCHEMA}.users"},
        )

        if sequence_name is None:
            raise RuntimeError(
                "Для users.id не настроена последовательность/IDENTITY. "
                "Настройте автоматическую генерацию id в PostgreSQL."
            )

        connection.execute(
            text(
                """
                SELECT setval(
                    CAST(:sequence_name AS regclass),
                    :next_value,
                    :is_called
                )
                """
            ),
            {
                "sequence_name": sequence_name,
                "next_value": max_id if max_id is not None else 1,
                "is_called": max_id is not None,
            },
        )


def main():
    try:
        # 5. Проверяем подключение и наличие таблицы.
        # create_all не изменяет структуру уже существующей таблицы.
        Base.metadata.create_all(engine)

        # 6. Для примера синхронизируем генератор id
        synchronize_id_sequence()

        # 7. Создаём фабрику сессий
        SessionLocal = sessionmaker(bind=engine)

        # 8. Ищем пользователя по email.
        # Если его нет — добавляем нового.
        user_was_added = False

        with SessionLocal.begin() as session:
            existing_user = session.scalar(
                select(User).where(
                    User.email == "ivan.orm.demo@mail.ru"
                )
            )

            if existing_user is None:
                new_user = User(
                    first_name="Иван",
                    last_name="Петров",
                    email="ivan.orm.demo@mail.ru",
                    country="Россия",
                    city="Москва",
                    created_at=date.today(),
                    is_active=True,
                )

                session.add(new_user)
                user_was_added = True

        # Сообщаем об успехе только после завершения commit
        if user_was_added:
            print("Пользователь успешно добавлен!")
        else:
            print("Пользователь с таким email уже существует.")

        # 9. Получаем пользователей из PostgreSQL
        with SessionLocal() as session:
            users = session.scalars(
                select(User).order_by(User.id)
            ).all()

            print("\nСписок пользователей:")

            for user in users:
                print(
                    f"ID: {user.id} | "
                    f"Имя: {user.first_name} | "
                    f"Фамилия: {user.last_name} | "
                )

    except Exception as error:
        print(f"Ошибка при работе с PostgreSQL: {error}")
        raise

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
