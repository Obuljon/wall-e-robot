use std::str::FromStr;

use sqlx::{
    Executor, PgPool, migrate::Migrator, postgres::PgConnectOptions, postgres::PgPoolOptions,
};

use crate::{config::Config, error::AppError};

static MIGRATOR: Migrator = sqlx::migrate!("./migrations");

pub async fn connect_database(config: &Config) -> Result<PgPool, AppError> {
    let schema = config.database_schema.clone();
    let quoted_schema = format!("\"{schema}\"");
    let search_path = quoted_schema.clone();
    let options = PgConnectOptions::from_str(&config.database_url)
        .map_err(|error| AppError::bad_request(format!("invalid DATABASE_URL value: {error}")))?;

    PgPoolOptions::new()
        .max_connections(10)
        .after_connect(move |connection, _metadata| {
            let quoted_schema = quoted_schema.clone();
            let search_path = search_path.clone();
            let schema = schema.clone();

            Box::pin(async move {
                if schema != "public" {
                    connection
                        .execute(format!("CREATE SCHEMA IF NOT EXISTS {quoted_schema}").as_str())
                        .await?;
                }
                connection
                    .execute(format!("SET search_path TO {search_path}").as_str())
                    .await?;
                Ok(())
            })
        })
        .connect_with(options)
        .await
        .map_err(AppError::from)
}

pub async fn run_migrations(pool: &PgPool) -> Result<(), AppError> {
    MIGRATOR.run(pool).await.map_err(AppError::from)
}
