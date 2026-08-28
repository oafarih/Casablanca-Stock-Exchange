import pytest

from src.scrape.scrape_leboursier import setup_driver


@pytest.mark.selenium
@pytest.mark.enable_socket
def test_setup_driver_launches_a_working_chrome_session():
    driver = setup_driver()
    try:
        driver.get("about:blank")
        assert driver.current_url == "about:blank"
    finally:
        driver.quit()
