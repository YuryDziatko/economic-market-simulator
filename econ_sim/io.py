from __future__ import annotations

from pathlib import Path
import pandas as pd


def _check_share(df: pd.DataFrame, col: str, name: str):
    value = float(pd.to_numeric(df[col], errors="raise").sum())
    if abs(value - 1.0) > 1e-6:
        raise ValueError(f"{name} shares must total 100%; currently {value:.4%}")


def load_settings(path: Path, *, validate_general: bool = True) -> dict:
    general_df = pd.read_excel(path, sheet_name="General_Settings", header=2)
    general_df = general_df.dropna(subset=["Key"])
    general = dict(zip(general_df["Key"].astype(str), general_df["Value"]))

    fiscal_share_keys = ["government_consumption_share", "general_transfer_share", "government_reserve_share"]
    if validate_general and all(k in general for k in fiscal_share_keys):
        fiscal_share_sum = sum(float(general[k]) for k in fiscal_share_keys)
        if abs(fiscal_share_sum - 1.0) > 1e-6:
            raise ValueError(
                "Government purchases + general transfers + reserve shares must total 100%; "
                f"currently {fiscal_share_sum:.2%}"
            )

    classes = pd.read_excel(path, sheet_name="Household_Classes", header=2)
    classes = classes[pd.to_numeric(classes["Order"], errors="coerce").notna()].copy()
    classes["Order"] = classes["Order"].astype(int)
    classes["Population Share"] = pd.to_numeric(classes["Population Share"], errors="raise")
    classes = classes.sort_values("Order")
    _check_share(classes, "Population Share", "Household class")

    sizes = pd.read_excel(path, sheet_name="Company_Settings", skiprows=3, nrows=3)
    sizes = sizes[["Size", "Share", "Fixed Cost / Revenue", "Variable Cost / Revenue", "Investment P0"]].copy()
    for col in ["Share", "Fixed Cost / Revenue", "Variable Cost / Revenue", "Investment P0"]:
        sizes[col] = pd.to_numeric(sizes[col], errors="raise")
    _check_share(sizes, "Share", "Company size")

    ownership = pd.read_excel(path, sheet_name="Company_Settings", skiprows=10, nrows=2)
    ownership = ownership[["Ownership", "Share"]].copy()
    ownership["Share"] = pd.to_numeric(ownership["Share"], errors="raise")
    _check_share(ownership, "Share", "Ownership")

    markets = pd.read_excel(path, sheet_name="Company_Settings", skiprows=16, nrows=3)
    markets = markets[["Market", "Product Share", "Min Firms", "Max Firms"]].copy()
    markets["Product Share"] = pd.to_numeric(markets["Product Share"], errors="raise")
    markets["Min Firms"] = pd.to_numeric(markets["Min Firms"], errors="raise").astype(int)
    markets["Max Firms"] = pd.to_numeric(markets["Max Firms"], errors="raise").astype(int)
    _check_share(markets, "Product Share", "Market")

    quantity = pd.read_excel(path, sheet_name="Quantity_Limits", header=2)
    quantity = quantity.dropna(subset=["Division", "Category"]).copy()
    quantity["Division"] = quantity["Division"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(2)
    quantity["Min Qty / Product"] = pd.to_numeric(quantity["Min Qty / Product"], errors="raise").astype(int)
    quantity["Max Qty / Product"] = pd.to_numeric(quantity["Max Qty / Product"], errors="raise").astype(int)
    if (quantity["Max Qty / Product"] < quantity["Min Qty / Product"]).any():
        raise ValueError("Quantity max cannot be less than quantity min")

    baskets = pd.read_excel(path, sheet_name="Consumption_Baskets", header=3)
    baskets = baskets.dropna(subset=["Division"]).copy()
    baskets["Division"] = baskets["Division"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(2)
    class_names = classes["Class"].astype(str).tolist()
    for class_name in class_names:
        if class_name not in baskets.columns:
            raise ValueError(f"Consumption_Baskets is missing class column: {class_name}")
        baskets[class_name] = pd.to_numeric(baskets[class_name], errors="raise")
        if (baskets[class_name] <= 0).any():
            raise ValueError("Consumption basket preference multipliers must be positive")

    employment = pd.read_excel(path, sheet_name="Employment_Settings", header=3)
    employment = employment[pd.to_numeric(employment["Order"], errors="coerce").notna()].copy()
    employment["Order"] = employment["Order"].astype(int)
    employment["Class"] = employment["Class"].astype(str)
    employment = employment.sort_values("Order")
    if employment["Class"].tolist() != class_names:
        raise ValueError("Employment_Settings classes/order must match Household_Classes")
    for col in ["Wage Multiplier", "Capital Income Weight", "Labor-Force Participation Multiplier"]:
        employment[col] = pd.to_numeric(employment[col], errors="raise")
        if (employment[col] <= 0).any():
            raise ValueError(f"Employment_Settings {col} values must be positive")

    government_transfers = pd.read_excel(path, sheet_name="Government_Transfers", header=3)
    government_transfers = government_transfers[pd.to_numeric(government_transfers["Order"], errors="coerce").notna()].copy()
    government_transfers["Order"] = government_transfers["Order"].astype(int)
    government_transfers["Class"] = government_transfers["Class"].astype(str)
    government_transfers = government_transfers.sort_values("Order")
    if government_transfers["Class"].tolist() != class_names:
        raise ValueError("Government_Transfers classes/order must match Household_Classes")
    government_transfers["Transfer Weight"] = pd.to_numeric(government_transfers["Transfer Weight"], errors="raise")
    if (government_transfers["Transfer Weight"] < 0).any():
        raise ValueError("Government transfer weights cannot be negative")

    government_demand = pd.read_excel(path, sheet_name="Government_Demand", header=3)
    government_demand = government_demand.dropna(subset=["Division"]).copy()
    government_demand["Division"] = government_demand["Division"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(2)
    government_demand["Government Weight"] = pd.to_numeric(government_demand["Government Weight"], errors="raise")
    if (government_demand["Government Weight"] < 0).any():
        raise ValueError("Government demand weights cannot be negative")

    savings_settings = pd.read_excel(path, sheet_name="Savings_Settings", header=3)
    savings_settings = savings_settings[pd.to_numeric(savings_settings["Order"], errors="coerce").notna()].copy()
    savings_settings["Order"] = savings_settings["Order"].astype(int)
    savings_settings["Class"] = savings_settings["Class"].astype(str)
    savings_settings = savings_settings.sort_values("Order")
    if savings_settings["Class"].tolist() != class_names:
        raise ValueError("Savings_Settings classes/order must match Household_Classes")
    for col in ["Base Savings Rate", "Minimum Rate", "Maximum Rate"]:
        savings_settings[col] = pd.to_numeric(savings_settings[col], errors="raise")
    if ((savings_settings[["Base Savings Rate", "Minimum Rate", "Maximum Rate"]]) < 0).any().any():
        raise ValueError("Savings rates cannot be negative")
    if (savings_settings["Maximum Rate"] > 1).any():
        raise ValueError("Savings maximum rates cannot exceed 100%")
    if (savings_settings["Minimum Rate"] > savings_settings["Maximum Rate"]).any():
        raise ValueError("Savings minimum rate cannot exceed maximum rate")

    investment_demand = pd.read_excel(path, sheet_name="Investment_Demand", header=3)
    investment_demand = investment_demand.dropna(subset=["Division"]).copy()
    investment_demand["Division"] = investment_demand["Division"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(2)
    investment_demand["Investment Weight"] = pd.to_numeric(investment_demand["Investment Weight"], errors="raise")
    if (investment_demand["Investment Weight"] < 0).any():
        raise ValueError("Investment demand weights cannot be negative")

    # Older settings workbooks remain supported; default category assumptions
    # are constructed from the seed products in run_simulation when absent.
    from .trade import validate_trade_weights
    with pd.ExcelFile(path) as xls:
        trade_settings = (validate_trade_weights(pd.read_excel(xls, sheet_name="Trade_Settings", header=3))
                          if "Trade_Settings" in xls.sheet_names else None)

    return {
        "trade_settings": trade_settings,
        "general": general,
        "classes": classes,
        "sizes": sizes,
        "ownership": ownership,
        "markets": markets,
        "quantity": quantity,
        "baskets": baskets,
        "employment": employment,
        "government_transfers": government_transfers,
        "government_demand": government_demand,
        "savings_settings": savings_settings,
        "investment_demand": investment_demand,
    }


def load_products(path: Path) -> pd.DataFrame:
    frames = []
    xls = pd.ExcelFile(path)
    for sheet in xls.sheet_names:
        df = pd.read_excel(path, sheet_name=sheet)
        if df.shape[1] < 5:
            continue
        df = df.iloc[:, :5].copy()
        df.columns = ["COICOP", "Category", "Product", "Unit", "Base_Price"]
        df = df.dropna(subset=["COICOP", "Product", "Base_Price"])
        df["Source_Sheet"] = sheet
        frames.append(df)
    products = pd.concat(frames, ignore_index=True)
    products["COICOP"] = products["COICOP"].astype(str).str.strip()
    products["Division"] = products["COICOP"].str.split(".").str[0].str.zfill(2)
    products["Category"] = products["Category"].astype(str).str.strip()
    products["Product"] = products["Product"].astype(str).str.strip()
    products["Unit"] = products["Unit"].astype(str).str.strip()
    products["Base_Price"] = pd.to_numeric(products["Base_Price"], errors="raise").astype(float)
    products = products.sort_values(["Division", "COICOP", "Category", "Product"]).reset_index(drop=True)
    products.insert(0, "Product_ID", [f"P{i:04d}" for i in range(1, len(products) + 1)])
    return products


def save_outputs(output_dir: Path, **frames):
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, df in frames.items():
        df.to_csv(output_dir / f"{name}.csv", index=False)

    # This workbook is convenience output when the project is run locally in PyCharm.
    excel_path = output_dir / "Simulation_Output_Phase6.xlsx"
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        preferred = [
            "yearly_summary", "monthly_macro", "monetary_monthly", "trade_monthly", "policy_history", "households", "companies",
            "products_seed", "products_final", "product_events", "production",
            "basket_calibration", "household_income_monthly", "government_monthly", "company_events", "market_events"
        ]
        for name in preferred:
            if name in frames:
                frames[name].to_excel(writer, sheet_name=name[:31], index=False)

    # product_monthly can contain hundreds of thousands of rows once innovation
    # compounds. It is always saved as CSV above, but intentionally omitted from
    # the convenience Excel workbook to keep normal PyCharm runs fast.

    # A dedicated working product database mirrors the user's idea of copying the
    # starting Product_List and then evolving it during the simulation.
    dynamic_path = output_dir / "Product_List_Simulation.xlsx"
    with pd.ExcelWriter(dynamic_path, engine="openpyxl") as writer:
        if "products_final" in frames:
            frames["products_final"].to_excel(writer, sheet_name="Products_Final", index=False)
        if "product_events" in frames:
            frames["product_events"].to_excel(writer, sheet_name="Product_Events", index=False)

    return excel_path
