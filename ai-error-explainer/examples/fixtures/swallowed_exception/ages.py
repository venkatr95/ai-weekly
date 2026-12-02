def parse_age(raw):
    try:
        return int(raw)
    except ValueError:
        return None
