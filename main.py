"""MoneyMakingMachine."""
import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()     # FIRST (see app.py): helper processes must never open a second app
    import app
    app.main()
