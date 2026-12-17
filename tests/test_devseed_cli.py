def test_trusted_demo_flag_is_wired(monkeypatch):
    """`python -m careledger.devseed --trusted-demo` must reach seed_trusted_demo (it once raised NameError)."""
    import careledger.devseed as ds

    called = {}
    monkeypatch.setattr(ds, "seed_trusted_demo", lambda engine, settings: called.setdefault("yes", True) or {"trusted": True})
    monkeypatch.setattr("careledger.settings.load_settings", lambda: type("S", (), {"database_url": "x", "seed_password": "p"})())
    monkeypatch.setattr("careledger.db.migrate", lambda url: None)
    monkeypatch.setattr("careledger.db.make_engine", lambda url: object())
    monkeypatch.setattr("careledger.users.seed_users", lambda engine, pw: None)
    ds.main(["--trusted-demo"])
    assert called == {"yes": True}
    src = open(ds.__file__, encoding="utf-8").read()
    assert src.rstrip().endswith("main()"), "the __main__ block must come last"
