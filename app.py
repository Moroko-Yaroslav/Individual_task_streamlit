
import sqlite3
import urllib.request
import json
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st


# Налаштування сторінки
st.set_page_config(
    page_title="Аналіз національних імен",
    layout="wide"
)

DATABASE = Path(__file__).parent / "database.sqlite"

GITHUB_RELEASE_API = (
    "https://api.github.com/repos/"
    "Moroko-Yaroslav/Individual_task_streamlit/"
    "releases/tags/v1.0"
)


def get_database_path():
    """Отримання бази даних локально або з GitHub Release."""

    if DATABASE.exists():
        return DATABASE

    request = urllib.request.Request(
        GITHUB_RELEASE_API,
        headers={"User-Agent": "Streamlit-App"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.loads(response.read().decode("utf-8"))

    asset = next(
        (
            item for item in release["assets"]
            if item["name"].lower().endswith(
                (".sqlite", ".sqlite3", ".db")
            )
        ),
        None
    )

    if asset is None:
        raise FileNotFoundError(
            "SQLite-файл не знайдено в GitHub Release v1.0."
        )

    download_request = urllib.request.Request(
        asset["browser_download_url"],
        headers={"User-Agent": "Streamlit-App"}
    )

    with urllib.request.urlopen(
        download_request,
        timeout=120
    ) as response:
        database_data = response.read()

    database_path = (
        Path(tempfile.gettempdir()) / "database.sqlite"
    )

    database_path.write_bytes(database_data)

    return database_path


@st.cache_data
def load_data():
    """Завантаження та базова перевірка даних із SQLite."""

    with sqlite3.connect(get_database_path()) as connection:
        data = pd.read_sql_query(
            "SELECT * FROM NationalNames",
            connection
        )

    required_columns = {"Name", "Year", "Gender", "Count"}
    missing_columns = required_columns - set(data.columns)

    if missing_columns:
        raise ValueError(
            "У таблиці NationalNames відсутні стовпці: "
            + ", ".join(sorted(missing_columns))
        )

    data["Year"] = pd.to_numeric(data["Year"], errors="coerce")
    data["Count"] = pd.to_numeric(data["Count"], errors="coerce")
    data = data.dropna(
        subset=["Name", "Year", "Gender", "Count"]
    )

    data["Name"] = data["Name"].astype(str)
    data["Gender"] = data["Gender"].astype(str)
    data["Year"] = data["Year"].astype(int)
    data["Count"] = data["Count"].astype(int)

    return data


# Завантаження бази даних
try:
    df = load_data()
except (
    sqlite3.Error,
    pd.errors.DatabaseError,
    FileNotFoundError,
    ValueError,
    urllib.error.URLError,
    TimeoutError
) as error:
    st.error(f"Не вдалося завантажити дані: {error}")
    st.stop()


# Заголовок і короткий опис
st.title("Аналіз національних імен")
st.write(
    "Інтерактивне дослідження популярності імен "
    "за роками та статтю на основі бази NationalNames."
)

st.markdown("Загальна кількість народжень:")
st.latex(r"N = \sum_{i=1}^{n} Count_i")


# Бічна панель
st.sidebar.header("Параметри")

min_year = int(df["Year"].min())
max_year = int(df["Year"].max())

if min_year == max_year:
    selected_years = (min_year, max_year)
    st.sidebar.write(f"Рік у наборі даних: {min_year}")
else:
    selected_years = st.sidebar.slider(
        "Діапазон років",
        min_value=min_year,
        max_value=max_year,
        value=(min_year, max_year)
    )

gender_option = st.sidebar.selectbox(
    "Стать",
    ["Усі", "Жіноча", "Чоловіча"]
)

name_search = st.sidebar.text_input(
    "Пошук імені",
    placeholder="Наприклад, John"
)

top_n = st.sidebar.number_input(
    "Кількість популярних імен",
    min_value=1,
    max_value=50,
    value=10,
    step=1
)

show_grid = st.sidebar.checkbox(
    "Показувати сітку графіків",
    value=True
)

chart_type = st.sidebar.radio(
    "Тип графіка",
    ["Лінійний", "Стовпчастий"]
)


# Фільтрація даних
filtered_df = df[
    df["Year"].between(selected_years[0], selected_years[1])
].copy()

gender_map = {
    "Жіноча": "F",
    "Чоловіча": "M"
}

if gender_option != "Усі":
    filtered_df = filtered_df[
        filtered_df["Gender"] == gender_map[gender_option]
    ]

if name_search.strip():
    filtered_df = filtered_df[
        filtered_df["Name"].str.contains(
            name_search.strip(),
            case=False,
            na=False
        )
    ]

if filtered_df.empty:
    st.warning("За вибраними параметрами даних не знайдено.")
    st.stop()


# Основні показники
st.header("Основні показники")

col1, col2, col3 = st.columns(3)
col1.metric("Кількість записів", f"{len(filtered_df):,}")
col2.metric("Унікальні імена", f"{filtered_df['Name'].nunique():,}")
col3.metric("Кількість народжень", f"{filtered_df['Count'].sum():,}")


# Вкладки
tab_overview, tab_names, tab_charts, tab_tasks = st.tabs(
    ["Загальний огляд", "Аналіз імен", "Графіки", "Завдання лабораторної"]
)


with tab_overview:
    st.header("Перші записи")
    st.dataframe(
        filtered_df.head(10),
        use_container_width=True,
        hide_index=True
    )

    st.header("Описова статистика")
    st.dataframe(
        filtered_df[["Year", "Count"]].describe(),
        use_container_width=True
    )

    st.header("Кількість унікальних імен за статтю")
    gender_stats = (
        filtered_df.groupby("Gender")["Name"]
        .nunique()
        .rename("Кількість унікальних імен")
        .reset_index()
    )
    gender_stats["Gender"] = gender_stats["Gender"].map(
        {"F": "Жіноча", "M": "Чоловіча"}
    ).fillna(gender_stats["Gender"])
    st.dataframe(gender_stats, use_container_width=True, hide_index=True)


with tab_names:
    st.header("Найпопулярніші імена")

    popular = (
        filtered_df.groupby("Name", as_index=False)["Count"]
        .sum()
        .sort_values("Count", ascending=False)
        .head(int(top_n))
    )
    st.dataframe(popular, use_container_width=True, hide_index=True)

    st.header("Гендерно-нейтральні імена")

    genders_per_name = df.groupby("Name")["Gender"].nunique()
    neutral_names = genders_per_name[genders_per_name == 2].index
    neutral_popular = (
        df[df["Name"].isin(neutral_names)]
        .groupby("Name", as_index=False)["Count"]
        .sum()
        .sort_values("Count", ascending=False)
        .head(int(top_n))
    )

    st.write(f"Кількість гендерно-нейтральних імен: {len(neutral_names)}")
    st.dataframe(
        neutral_popular,
        use_container_width=True,
        hide_index=True
    )

    st.header("Поширеність вибраного імені")
    if name_search.strip():
        exact_name = filtered_df[
            filtered_df["Name"].str.casefold()
            == name_search.strip().casefold()
        ]
        if exact_name.empty:
            st.info("Точного збігу імені не знайдено.")
        else:
            st.metric(
                "Загальна кількість",
                f"{exact_name['Count'].sum():,}"
            )
            st.dataframe(
                exact_name,
                use_container_width=True,
                hide_index=True
            )
    else:
        st.info("Введіть ім'я в бічній панелі для детального перегляду.")


with tab_charts:
    st.header("Кількість народжень за роками")

    yearly_data = (
        filtered_df.groupby(["Year", "Gender"])["Count"]
        .sum()
        .unstack(fill_value=0)
    )

    fig, ax = plt.subplots(figsize=(10, 5))

    if chart_type == "Лінійний":
        yearly_data.plot(kind="line", marker="o", ax=ax)
    else:
        yearly_data.plot(kind="bar", ax=ax)

    ax.set_title("Кількість народжень за роками")
    ax.set_xlabel("Рік")
    ax.set_ylabel("Кількість народжень")
    ax.grid(show_grid)
    ax.legend(
        ["Дівчатка" if column == "F" else "Хлопчики"
         for column in yearly_data.columns]
    )
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    st.header("Порівняння імен John та Mary")

    comparison = df[
        df["Name"].isin(["John", "Mary"])
        & df["Year"].between(selected_years[0], selected_years[1])
    ]

    if gender_option != "Усі":
        comparison = comparison[
            comparison["Gender"] == gender_map[gender_option]
        ]

    comparison = (
        comparison.groupby(["Year", "Name"])["Count"]
        .sum()
        .unstack(fill_value=0)
    )

    if comparison.empty:
        st.info("Немає даних для порівняння John та Mary.")
    else:
        fig2, ax2 = plt.subplots(figsize=(10, 5))
        comparison.plot(kind="line", marker="o", ax=ax2)
        ax2.set_title("Популярність імен John та Mary за роками")
        ax2.set_xlabel("Рік")
        ax2.set_ylabel("Кількість")
        ax2.grid(show_grid)
        fig2.tight_layout()
        st.pyplot(fig2)
        plt.close(fig2)


with tab_tasks:
    st.header("Завдання попередньої лабораторної")

    task_number = st.selectbox(
        "Виберіть завдання",
        [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12,
         18, 19, 20, 21, 23, 25, 27]
    )

    st.session_state["last_task"] = task_number

    if task_number == 1:
        st.write("Перші 8 рядків")
        st.dataframe(df.head(8), use_container_width=True)

    elif task_number == 2:
        st.write("Останні 8 рядків")
        st.dataframe(df.tail(8), use_container_width=True)

    elif task_number == 3:
        st.write("Назви стовпців")
        st.write(df.columns.tolist())

    elif task_number == 4:
        info = pd.DataFrame({
            "Стовпець": df.columns,
            "Тип даних": df.dtypes.astype(str).values,
            "Непорожні значення": df.notna().sum().values
        })
        st.dataframe(info, use_container_width=True, hide_index=True)

    elif task_number == 5:
        st.metric("Кількість унікальних імен", df["Name"].nunique())

    elif task_number == 6:
        result = (
            df.groupby("Gender")["Name"]
            .nunique()
            .rename("Кількість унікальних імен")
            .reset_index()
        )
        st.dataframe(result, use_container_width=True, hide_index=True)

    elif task_number == 7:
        result = df[
            (df["Year"] == 2010) & (df["Gender"] == "M")
        ].nlargest(5, "Count")
        if result.empty:
            st.info("Дані для цього завдання відсутні.")
        else:
            st.dataframe(
                result[["Name", "Count"]],
                use_container_width=True,
                hide_index=True
            )

    elif task_number == 8:
        result = df.loc[df["Count"].idxmax()]
        st.dataframe(result.to_frame("Значення"))

    elif task_number == 9:
        minimum = df["Count"].min()
        number_of_records = (df["Count"] == minimum).sum()
        st.write(f"Мінімальне Count: {minimum}")
        st.write(f"Кількість записів: {number_of_records}")

    elif task_number == 10:
        result = (
            df.groupby("Year")["Name"]
            .nunique()
            .rename("Кількість унікальних імен")
            .reset_index()
        )
        st.dataframe(result, use_container_width=True, hide_index=True)

    elif task_number == 11:
        result = df.groupby("Year")["Name"].nunique()
        st.write(f"Рік: {result.idxmax()}")
        st.write(f"Кількість: {result.max()}")

    elif task_number == 12:
        result = df[df["Year"] == 2008]
        if result.empty:
            st.info("Дані за 2008 рік відсутні.")
        else:
            result = result.loc[result["Count"].idxmax()]
            st.dataframe(result.to_frame("Значення"))

    elif task_number == 18:
        result = (
            df.groupby(["Year", "Gender"])["Count"]
            .sum()
            .unstack(fill_value=0)
        )
        if {"F", "M"}.issubset(result.columns):
            st.write(
                "Кількість років, коли дівчаток народилося більше: "
                f"{int((result['F'] > result['M']).sum())}"
            )
        else:
            st.warning("Недостатньо даних для порівняння.")

    elif task_number == 19:
        result = (
            df.groupby(["Year", "Gender"])["Count"]
            .sum()
            .unstack(fill_value=0)
        )
        st.line_chart(result)

    elif task_number == 20:
        result = df.groupby("Name")["Gender"].nunique()
        st.metric(
            "Кількість гендерно-нейтральних імен",
            int((result == 2).sum())
        )

    elif task_number == 21:
        result = df[
            (df["Name"] == "Barbara") & (df["Gender"] == "M")
        ]
        st.metric(
            "Кількість хлопчиків з іменем Barbara",
            int(result["Count"].sum())
        )

    elif task_number == 23:
        total_years = df["Year"].nunique()
        result = (
            df.groupby(["Name", "Gender"])["Year"]
            .nunique()
            .unstack(fill_value=0)
        )

        if {"F", "M"}.issubset(result.columns):
            names = result[
                (result["F"] == total_years)
                & (result["M"] == total_years)
            ].index

            popular_names = (
                df[df["Name"].isin(names)]
                .groupby("Name", as_index=False)["Count"]
                .sum()
                .sort_values("Count", ascending=False)
                .head(10)
            )
            st.dataframe(
                popular_names,
                use_container_width=True,
                hide_index=True
            )
        else:
            st.warning("Недостатньо даних для порівняння.")

    elif task_number == 25:
        result = df[df["Name"].isin(["John", "Mary"])]
        result = (
            result.groupby(["Year", "Name"])["Count"]
            .sum()
            .unstack(fill_value=0)
        )
        st.line_chart(result)

    elif task_number == 27:
        result = (
            df.groupby(["Year", "Name"], as_index=False)["Count"]
            .sum()
        )
        maximum = result.groupby("Year")["Count"].transform("max")
        popular_names = result[result["Count"] == maximum]
        st.dataframe(
            popular_names,
            use_container_width=True,
            hide_index=True
        )


# Експорт відфільтрованих даних
st.sidebar.divider()
st.sidebar.header("Експорт")

csv_data = filtered_df.to_csv(index=False).encode("utf-8-sig")

st.sidebar.download_button(
    "Завантажити CSV",
    data=csv_data,
    file_name="analysis_results.csv",
    mime="text/csv"
)

st.caption("Навчальний вебзастосунок на базі Streamlit, Pandas і Matplotlib.")
