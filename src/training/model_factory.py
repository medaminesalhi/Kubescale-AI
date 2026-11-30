
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def create_model(name, params, common):

    seed = common["random_state"]
    workers = common["n_jobs"]

    if name == "ridge":

        return Pipeline([
            ("scaler", StandardScaler()),
            ("model", Ridge(**params)),
        ])

    if name == "random_forest":

        return RandomForestRegressor(
            **params,
            random_state=seed,
            n_jobs=workers,
        )

    if name == "xgboost":

        from xgboost import XGBRegressor

        return XGBRegressor(
            **params,
            objective="reg:squarederror",
            tree_method="hist",
            random_state=seed,
            n_jobs=workers,
        )

    if name == "lightgbm":

        from lightgbm import LGBMRegressor

        return LGBMRegressor(
            **params,
            objective="regression",
            random_state=seed,
            n_jobs=workers,
            verbosity=-1,
        )

    if name == "catboost":

        from catboost import CatBoostRegressor

        return CatBoostRegressor(
            **params,
            loss_function="RMSE",
            random_seed=seed,
            thread_count=workers,
            verbose=False,
            allow_writing_files=False,
        )

    raise ValueError(f"Unsupported model: {name}")
