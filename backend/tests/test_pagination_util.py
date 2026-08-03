from util.pagination import normalize_page_params, pagination_meta


def test_normalize_page_params_defaults():
    page, size, offset = normalize_page_params(None, None)
    assert (page, size, offset) == (1, 10, 0)


def test_normalize_page_params_offset():
    page, size, offset = normalize_page_params(3, 25)
    assert (page, size, offset) == (3, 25, 50)


def test_pagination_meta_flags():
    meta = pagination_meta(total_count=237, page=1, page_size=10)
    assert meta["count"] == 237
    assert meta["total_records"] == 237
    assert meta["total_pages"] == 24
    assert meta["has_next"] is True
    assert meta["has_previous"] is False

    last = pagination_meta(total_count=237, page=24, page_size=10)
    assert last["has_next"] is False
    assert last["has_previous"] is True
