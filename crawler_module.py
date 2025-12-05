# crawler_module.py

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.common.action_chains import ActionChains # Thêm import này
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException
import undetected_chromedriver as uc
import re
import time
from datetime import datetime

# --- Cấu hình chung cho VNUA ---
VNUA_KEYWORDS = [
    "Vietnam National University of Agriculture",
    "VNUA",
    "Học Viện Nông nghiệp Việt Nam",
    "HVNNVN",
    "Hoc Vien Nong Nghiep Viet Nam",
    "Vietnam National Univ. of Agriculture"
]

# --- Hàm hỗ trợ khởi tạo WebDriver ---
def get_chrome_driver(headless=False):
    options = Options()
    if headless:
        options.add_argument("--headless")
    options.add_argument("--disable-logging")
    options.add_argument("--log-level=3")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-gpu")
    #options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
    
    # CHÚ Ý: Cần đảm bảo đường dẫn này chính xác hoặc chromedriver.exe nằm trong PATH
    chrome_driver_path = r"C:\Users\Admin\Desktop\chromedriver-win64\chromedriver-win64\chromedriver.exe" 
    
    try:
        service = Service(chrome_driver_path)
        driver = uc.Chrome(service=service, options=options)
    except WebDriverException as e:
        print(f"Lỗi khi khởi tạo undetected_chromedriver: {e}")
        print("Vui lòng đảm bảo Chrome đã được cài đặt và chromedriver tương thích có trong PATH, hoặc chỉ định đường dẫn thủ công nếu cần.")
        raise
    return driver

# --- Hàm chung để lấy meta content ---
def get_meta_content(driver_obj, name):
    try:
        element = WebDriverWait(driver_obj, 5).until(EC.presence_of_element_located((By.CSS_SELECTOR, f'meta[name="{name}"]')))
        return element.get_attribute("content")
    except (TimeoutException, NoSuchElementException):
        return None

# --- Hàm kiểm tra tác giả VNUA ---
def has_vnua_author(authors_info, keywords):
    for author_info in authors_info:
        affiliations = author_info.get("affiliations", "")
        if any(keyword.lower() in affiliations.lower() for keyword in keywords):
            return True
    return False

# --- Hàm tính điểm tác giả ---
def calculate_author_points(total_points, num_authors):
    if num_authors == 0:
        return []
    first_author_points = total_points * 0.3
    remaining_points = total_points * 0.7
    per_author_points = remaining_points / num_authors
    points = [first_author_points + per_author_points]
    points.extend([per_author_points] * (num_authors - 1))
    return points

# --- Hàm crawl chi tiết một bài báo từ ScienceDirect ---
def crawl_single_sciencedirect_article(url, driver_obj):
    print(f"Crawling detailed ScienceDirect article: {url}")
    
    try:
        driver_obj.get(url)

        # Lấy thông tin từ meta tags
        article_pii = get_meta_content(driver_obj, "citation_pii")
        article_id_from_meta = get_meta_content(driver_obj, "citation_id") 
        title = get_meta_content(driver_obj, "citation_title")
        issn = get_meta_content(driver_obj, "citation_issn")
        journal = get_meta_content(driver_obj, "citation_journal_title")
        publication_date = get_meta_content(driver_obj, "citation_publication_date")
        
        # Lấy danh sách họ tên tác giả
        authors_group_text = []
        try:
            given_names = driver_obj.find_elements(By.CSS_SELECTOR, 'span.given-name')
            surnames = driver_obj.find_elements(By.CSS_SELECTOR, 'span.surname')
            authors_group_text = [f"{surname.text.strip()} {given.text.strip()}" for surname, given in zip(surnames, given_names)]
        except Exception:
            authors_group_text = []
        authors_group_str = "; ".join(authors_group_text)

        # Lấy thông tin cơ quan liên kết của từng tác giả
        all_individual_authors_info = []
        author_buttons = []

        if article_id_from_meta: # Kiểm tra article_id_from_meta 
            try:
                author_buttons = WebDriverWait(driver_obj, 5).until(
                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, 'button[data-xocs-content-id^="au"]'))
                )
            except TimeoutException:
                pass
        
        if not author_buttons: # Nếu không có article_id_from_meta hoặc không tìm thấy nút theo selector đầu tiên
            selectors_for_author_buttons = [ # Danh sách các CSS selector để tìm author buttons
                'button[data-xocs-content-id^="au"]',
                'button[data-xocs-content-id^="aep-author-id"]',
                'button[data-xocs-content-id^="con"]',
                'button[data-xocs-content-id^="ath"]'
            ]
            for selector in selectors_for_author_buttons:
                try:
                    current_buttons = WebDriverWait(driver_obj, 5).until(
                        EC.presence_of_all_elements_located((By.CSS_SELECTOR, selector))
                    )
                    if current_buttons:  # Nếu tìm thấy thì dừng
                        author_buttons = current_buttons
                        break
                except TimeoutException:
                    continue

        for index, author_button in enumerate(author_buttons):
            try:
                driver_obj.execute_script("arguments[0].click();", author_button)

                affiliation_elements = WebDriverWait(driver_obj, 5).until(
                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, ".affiliation")))
                affiliations = [element.text.strip() for element in affiliation_elements]
                
                all_individual_authors_info.append({
                        "author": authors_group_text[index],
                        "affiliations": "; ".join(affiliations)
                    })

                close_button = WebDriverWait(driver_obj, 5).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, ".side-panel-close-btn"))
                    )
                close_button.click()
                time.sleep(1)
            except Exception:
                all_individual_authors_info.append({"author": authors_group_text[index], "affiliations": "Không tìm thấy"})

        if not has_vnua_author(all_individual_authors_info, VNUA_KEYWORDS):
            print("Không tìm thấy tác giả VNUA. Bỏ qua bài báo.")
            return None 

        total_points_article = 1 
        author_points_list = calculate_author_points(total_points_article, len(all_individual_authors_info))

        result_records = []
        for i, author_info in enumerate(all_individual_authors_info):
            individual_point = author_points_list[i] if i < len(author_points_list) else 0.0

            record = {
                "Article_ID": article_pii,
                "Title": title,
                "ISSN": issn,
                "Journal": journal,
                "Publication Date": publication_date, 
                "Authors": authors_group_str, 
                "Total_Point": total_points_article, 
                "Author": author_info["author"], 
                "Affiliation": author_info["affiliations"], 
                "Point": individual_point, 
            }
            result_records.append(record)
        
        return result_records 

    except TimeoutException:
        print(f"Timeout khi crawl {url}. Trang tải quá lâu hoặc selector sai.")
        return {"error": f"Timeout: Trang tải quá lâu hoặc selector HTML sai. URL: {url}"}
    except NoSuchElementException:
        print(f"Không tìm thấy phần tử cần thiết trên {url}. Selector HTML có thể sai.")
        return {"error": f"Không tìm thấy phần tử: Selector HTML có thể sai. URL: {url}"}
    except WebDriverException as e:
        print(f"Lỗi WebDriver khi crawl {url}: {e}")
        return {"error": f"Lỗi trình duyệt WebDriver: {e}. URL: {url}"}
    except Exception as e:
        print(f"Lỗi không xác định khi crawl {url}: {e}")
        return {"error": f"Lỗi không xác định khi crawl: {e}. URL: {url}"}


# --- Hàm crawl chi tiết một bài báo từ Springer ---
def crawl_single_springer_article(url, driver_obj):
    print(f"Crawling detailed Springer article: {url}")
    data = {}
    try:
        driver_obj.get(url)
        WebDriverWait(driver_obj, 30).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'h1[data-test="article-title"]')) # Mẫu selector
        )

        title = get_meta_content(driver_obj, "citation_title")
        journal = get_meta_content(driver_obj, "citation_journal_title")
        issn = get_meta_content(driver_obj, "citation_issn")
        publication_date_str = get_meta_content(driver_obj, "citation_publication_date")
        
        formatted_publication_date = None
        if publication_date_str:
            try:
                dt_obj = None
                date_formats = ['%Y/%m/%d', '%Y-%m-%d', '%Y', '%d %B %Y', '%B %d, %Y', '%b %d, %Y']
                for fmt in date_formats:
                    try:
                        dt_obj = datetime.strptime(publication_date_str, fmt)
                        break
                    except ValueError:
                        pass
                if dt_obj:
                    formatted_publication_date = dt_obj.strftime('%d/%m/%Y')
                else:
                    formatted_publication_date = publication_date_str
            except Exception as e:
                print(f"Lỗi khi định dạng ngày '{publication_date_str}': {e}")
                formatted_publication_date = publication_date_str

        authors_group_list = []
        try:
            # Selector mẫu cho danh sách tác giả trên Springer
            author_elements = driver_obj.find_elements(By.CSS_SELECTOR, 'li.c-author-list__item a.c-author-list__link, span.c-author-list__item span.c-author')
            authors_group_list = [a.text.strip() for a in author_elements if a.text.strip()]
            authors_group_str = "; ".join(authors_group_list)
        except Exception as e:
            print(f"Lỗi khi lấy nhóm tác giả Springer: {e}")
            authors_group_str = ""

        all_individual_authors_info = []
        if authors_group_list:
            for author_name_in_group in authors_group_list:
                affiliation_text = "Không tìm thấy" 
                try:
                    # Cần tìm kiếm affiliation trực tiếp hoặc qua meta
                    meta_affiliation = get_meta_content(driver_obj, f"citation_author_institution")
                    if meta_affiliation:
                        affiliation_text = meta_affiliation
                    else:
                        # Ví dụ: lấy từ div chứa tất cả affiliations
                        all_affiliations_div = driver_obj.find_element(By.CSS_SELECTOR, '.c-article-author-affiliation-list') 
                        if all_affiliations_div:
                             affiliation_text = all_affiliations_div.text.strip()
                except Exception:
                    pass

                all_individual_authors_info.append({
                    "author": author_name_in_group,
                    "affiliations": affiliation_text
                })

        if not has_vnua_author(all_individual_authors_info, VNUA_KEYWORDS):
            print("Không tìm thấy tác giả VNUA. Bỏ qua bài báo.")
            return None 

        total_points_article = 1
        author_points_list = calculate_author_points(total_points_article, len(all_individual_authors_info))

        result_records = []
        for i, author_info in enumerate(all_individual_authors_info):
            individual_point = author_points_list[i] if i < len(author_points_list) else 0.0

            record = {
                "Title": title,
                "ISSN": issn,
                "Journal": journal,
                "Publication Date": formatted_publication_date,
                "Authors": authors_group_str, 
                "Points_x": total_points_article, 
                "Author": author_info["author"], 
                "Affiliation": author_info["affiliations"], 
                "Points_y": individual_point, 
            }
            result_records.append(record)
        
        return result_records

    except TimeoutException:
        print(f"Timeout khi crawl {url}. Trang tải quá lâu hoặc selector sai.")
        return {"error": f"Timeout: Trang tải quá lâu hoặc selector HTML sai. URL: {url}"}
    except NoSuchElementException:
        print(f"Không tìm thấy phần tử cần thiết trên {url}. Selector HTML có thể sai.")
        return {"error": f"Không tìm thấy phần tử: Selector HTML có thể sai. URL: {url}"}
    except Exception as e:
        print(f"Lỗi không xác định khi crawl Springer {url}: {e}")
        return {"error": f"Lỗi không xác định khi crawl: {e}. URL: {url}"}


# --- Hàm crawl chi tiết một bài báo từ ResearchGate ---
def crawl_single_researchgate_article(url, driver_obj):
    print(f"Crawling detailed ResearchGate article: {url}")
    try:
        driver_obj.get(url)
        WebDriverWait(driver_obj, 30).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'h1.nova-legacy-e-text--size-xl')) # Mẫu selector RG
        )
        driver_obj.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(2) 

        title_tag = driver_obj.find_element(By.CSS_SELECTOR, 'h1.nova-legacy-e-text--size-xl')
        title = title_tag.text.strip() if title_tag else None
        
        journal_tag = driver_obj.find_element(By.CSS_SELECTOR, 'a[data-testid="publication-reference-link"]')
        journal = journal_tag.text.strip() if journal_tag else None

        date_tag = driver_obj.find_element(By.CSS_SELECTOR, 'div[data-testid="publication-detail-date"]') 
        publication_date_str = date_tag.text.strip() if date_tag else None
        formatted_publication_date = None
        if publication_date_str:
            year_match = re.search(r'\b(19|20)\d{2}\b', publication_date_str)
            if year_match:
                formatted_publication_date = f"01/01/{year_match.group(0)}" 
            else:
                formatted_publication_date = publication_date_str

        authors_group_list = []
        try:
            author_elements = driver_obj.find_elements(By.CSS_SELECTOR, 'div.nova-legacy-v-person-list__item span.nova-legacy-e-text--size-m') 
            authors_group_list = [a.text.strip() for a in author_elements if a.text.strip()]
            authors_group_str = "; ".join(authors_group_list)
        except Exception as e:
            print(f"Lỗi khi lấy nhóm tác giả ResearchGate: {e}")
            authors_group_str = ""

        all_individual_authors_info = []
        if authors_group_list:
            for author_name_in_group in authors_group_list:
                affiliation_text = "Không tìm thấy"
                meta_affiliation = get_meta_content(driver_obj, f"citation_author_institution")
                if meta_affiliation:
                    affiliation_text = meta_affiliation
                else:
                    pass # Cần thêm logic tìm affiliation cụ thể cho RG
                
                all_individual_authors_info.append({
                    "author": author_name_in_group,
                    "affiliations": affiliation_text
                })

        issn = get_meta_content(driver_obj, "citation_issn") 
        if not issn:
            issn_element = driver_obj.find_element(By.XPATH, "//div[contains(text(), 'ISSN')]") # Mẫu
            if issn_element:
                issn_match = re.search(r'\d{4}-\d{3}[\dX]', issn_element.text)
                issn = issn_match.group(0) if issn_match else None


        if not has_vnua_author(all_individual_authors_info, VNUA_KEYWORDS):
            print("Không tìm thấy tác giả VNUA. Bỏ qua bài báo.")
            return None 

        total_points_article = 1
        author_points_list = calculate_author_points(total_points_article, len(all_individual_authors_info))

        result_records = []
        for i, author_info in enumerate(all_individual_authors_info):
            individual_point = author_points_list[i] if i < len(author_points_list) else 0.0

            record = {
                "Title": title,
                "ISSN": issn,
                "Journal": journal,
                "Publication Date": formatted_publication_date,
                "Authors": authors_group_str, 
                "Points_x": total_points_article, 
                "Author": author_info["author"], 
                "Affiliation": author_info["affiliations"], 
                "Points_y": individual_point, 
            }
            result_records.append(record)
        
        return result_records

    except TimeoutException:
        print(f"Timeout khi crawl {url}. Trang tải quá lâu hoặc selector sai.")
        return {"error": f"Timeout: Trang tải quá lâu hoặc selector HTML sai. URL: {url}"}
    except NoSuchElementException:
        print(f"Không tìm thấy phần tử cần thiết trên {url}. Selector HTML có thể sai.")
        return {"error": f"Không tìm thấy phần tử: Selector HTML có thể sai. URL: {url}"}
    except Exception as e:
        print(f"Lỗi không xác định khi crawl ResearchGate {url}: {e}")
        return {"error": f"Lỗi không xác định khi crawl: {e}. URL: {url}"}

# --- Hàm crawl để tìm các bài báo GẦN ĐÂY từ một nhà xuất bản ---
# Hàm này sẽ được gọi khi bạn nhấn nút "Cập nhật"
def crawl_recent_articles(publisher_name):
    driver_obj = None
    current_year = datetime.now().year
    all_crawled_articles = []
    try:
        driver_obj = get_chrome_driver(headless=False) # Luôn chạy headless

        if publisher_name == "ScienceDirect":
            search_url =f"https://www.sciencedirect.com/search?affiliations=%22vietnam+national+university+of+agriculture%22&years={current_year}" # Ví dụ: Tìm kiếm "agriculture" trong năm 2024
            driver_obj.get(search_url)
            print(f"Đang tìm kiếm bài báo gần đây trên ScienceDirect từ: {search_url}")
            time.sleep(5) # Chờ trang tải đầy đủ kết quả tìm kiếm

            # Tìm các link đến từng bài báo trên trang kết quả
            article_links_elements = driver_obj.find_elements(By.CSS_SELECTOR, 'a.result-list-title-link') 
            article_urls = [link.get_attribute('href') for link in article_links_elements if link.get_attribute('href')]
            
            # Chỉ crawl một số lượng giới hạn để tránh quá tải
            num_articles_to_crawl = 5 # Có thể tăng lên nếu muốn nhiều hơn
            for i, article_url in enumerate(article_urls[:num_articles_to_crawl]):
                if i >= num_articles_to_crawl: break
                print(f"Đang crawl bài báo {i+1}/{num_articles_to_crawl} từ ScienceDirect: {article_url}")
                result = crawl_single_sciencedirect_article(article_url, driver_obj)
                if result and 'error' not in result:
                    all_crawled_articles.extend(result)
                elif result: # Nếu có lỗi từ hàm crawl_single_sciencedirect_article
                    print(f"Lỗi khi crawl chi tiết bài {article_url}: {result['error']}")
                time.sleep(2) # Thời gian chờ giữa các lần crawl để tránh bị chặn

        elif publisher_name == "Springer":
            latest_articles_url = "https://link.springer.com/journal/10000/latest"
            driver_obj.get(latest_articles_url)
            print(f"Đang tìm kiếm bài báo gần đây trên Springer từ: {latest_articles_url}")
            time.sleep(5)

            # Tìm các link đến từng bài báo trên trang kết quả
            article_links_elements = driver_obj.find_elements(By.CSS_SELECTOR, 'a.title') 
            article_urls = [link.get_attribute('href') for link in article_links_elements if link.get_attribute('href')]

            num_articles_to_crawl = 5
            for i, article_url in enumerate(article_urls[:num_articles_to_crawl]):
                if i >= num_articles_to_crawl: break
                print(f"Đang crawl bài báo {i+1}/{num_articles_to_crawl} từ Springer: {article_url}")
                result = crawl_single_springer_article(article_url, driver_obj)
                if result and 'error' not in result:
                    all_crawled_articles.extend(result)
                elif result:
                    print(f"Lỗi khi crawl chi tiết bài {article_url}: {result['error']}")
                time.sleep(2)

        elif publisher_name == "ResearchGate":
            search_url = "https://www.researchgate.net/search/publication?q=agriculture+vietnam" 
            driver_obj.get(search_url)
            print(f"Đang tìm kiếm bài báo gần đây trên ResearchGate từ: {search_url}")
            time.sleep(10)

            # Có thể cần cuộn trang để tải thêm kết quả
            for _ in range(3): # Cuộn 3 lần
                driver_obj.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
            
            # Tìm các link đến từng bài báo trên trang kết quả
            article_links_elements = driver_obj.find_elements(By.CSS_SELECTOR, 'a.nova-legacy-v-publication-item__title') # Mẫu
            article_urls = [link.get_attribute('href') for link in article_links_elements if link.get_attribute('href')]

            num_articles_to_crawl = 5
            for i, article_url in enumerate(article_urls[:num_articles_to_crawl]):
                if i >= num_articles_to_crawl: break
                print(f"Đang crawl bài báo {i+1}/{num_articles_to_crawl} từ ResearchGate: {article_url}")
                result = crawl_single_researchgate_article(article_url, driver_obj)
                if result and 'error' not in result:
                    all_crawled_articles.extend(result)
                elif result:
                    print(f"Lỗi khi crawl chi tiết bài {article_url}: {result['error']}")
                time.sleep(2)

        else:
            return {"error": "Nhà xuất bản không được hỗ trợ để crawl bài báo gần đây."}

    except Exception as e:
        print(f"Lỗi chung khi crawl bài báo gần đây từ {publisher_name}: {e}")
        return {"error": f"Lỗi trong quá trình tìm kiếm bài báo gần đây: {e}"}
    finally:
        if driver_obj:
            driver_obj.quit()
    
    return all_crawled_articles # Trả về danh sách tất cả các bài báo tìm được

def crawl_articles_for_update(publisher_name):
    """
    Hàm này được thiết kế để tự động crawl các bài báo mới/gần đây từ một nhà xuất bản.
    """
    return crawl_recent_articles(publisher_name)

def crawl_single_article_by_publisher(publisher_name, url):
    """
    Hàm này dùng để crawl thông tin chi tiết của một bài báo từ một URL cụ thể.
    """
    driver_obj = None
    try:
        driver_obj = get_chrome_driver(headless=False)
        if publisher_name == "ScienceDirect":
            return crawl_single_sciencedirect_article(url, driver_obj)
        elif publisher_name == "Springer":
            return crawl_single_springer_article(url, driver_obj)
        elif publisher_name == "ResearchGate":
            return crawl_single_researchgate_article(url, driver_obj)
        else:
            return {"error": "Nhà xuất bản không được hỗ trợ để crawl URL đơn lẻ."}
    except Exception as e:
        return {"error": f"Lỗi khởi tạo trình duyệt hoặc lỗi chung khi crawl URL đơn lẻ: {e}"}
    finally:
        if driver_obj:
            driver_obj.quit()

            # ==================== HÀM CHÍNH MỚI - THÊM VÀO CUỐI FILE ====================
import random  # Thêm import này nếu chưa có ở đầu file

def crawl_articles_for_update(publisher_name=None):
    """
    Hàm chính để crawl từ cả 3 nguồn
    """
    driver = get_chrome_driver(headless=False)
    all_records = []
    
    sources = [
        ("ScienceDirect", "https://www.sciencedirect.com/search?affiliations=vietnam%20national%20university%20of%20agriculture&show=100&sortBy=date", "a.result-list-title-link"),
        ("Springer", "https://link.springer.com/search?query=%22Vietnam%20National%20University%20of%20Agriculture%22%20OR%20VNUA&facet-content-type=Article", "a[data-test='title-link']"),
        ("ResearchGate", "https://www.researchgate.net/search/publication?q=%22Vietnam%20National%20University%20of%20Agriculture%22%20OR%20VNUA", "a[href*='/publication/']")
    ]
    
    for name, search_url, selector in sources:
        # Nếu chỉ crawl 1 publisher
        if publisher_name and publisher_name != name:
            continue
            
        print(f"\n=== ĐANG CRAWL {name} ===")
        driver.get(search_url)
        time.sleep(10)
        
        if "researchgate" in search_url:
            for _ in range(5):
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(3)
        
        # Tìm links
        links = driver.find_elements(By.CSS_SELECTOR, selector)
        urls = [l.get_attribute("href") for l in links if l.get_attribute("href")][:10]  # Lấy 10 bài
        
        print(f"   Tìm thấy {len(urls)} bài")
        
        for i, url in enumerate(urls):
            print(f"   [{i+1}/{len(urls)}] ", end="")
            
            if name == "ScienceDirect":
                recs = crawl_single_sciencedirect_article(url, driver)
            elif name == "Springer":
                recs = crawl_single_springer_article(url, driver)
            else:
                recs = crawl_single_researchgate_article(url, driver)
            
            if recs:
                all_records.extend(recs)
                print(f"+{len(recs)}")
            else:
                print("-")
            
            time.sleep(random.uniform(3, 6))
    
    driver.quit()
    return all_records