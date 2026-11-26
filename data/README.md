# Data

`python run_pipeline.py` downloads the Online Retail II workbook from the
[UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/502/online+retail+ii)
into `data/raw/`, converts it to CSV and builds `data/retail.db` (SQLite, about 70 MB).
None of these files are committed. The dataset is licensed under CC BY 4.0.
