# -*- coding: utf-8 -*-
import os
import re
import requests
import zipfile
import time
import random
import json
from urllib.parse import quote
from flask import Flask, request, jsonify, make_response
from flask_cors import CORS
from docx import Document
from openpyxl import Workbook, load_workbook
from openai import OpenAI

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

TEMP_DIR = "tender_cache"
API_KEY = "sk-or-vv-aca9c30e3632a0fa7309b3393606983fb171309ad83cb225836c2ec62d8bd3ab"

client = OpenAI(api_key=API_KEY, base_url="https://api.vsegpt.ru/v1")

if not os.path.exists(TEMP_DIR):
    os.makedirs(TEMP_DIR)

# Кэш для цен
PRICE_CACHE = {}
PRICE_CACHE_FILE = os.path.join(TEMP_DIR, 'price_cache.json')
SEARCH_COUNT = 0
MAX_SEARCHES_PER_SESSION = 10
SEARCH_SESSION = requests.Session()

if os.path.exists(PRICE_CACHE_FILE):
    try:
        with open(PRICE_CACHE_FILE, 'r', encoding='utf-8') as f:
            PRICE_CACHE = json.load(f)
        print(f"✅ Загружено {len(PRICE_CACHE)} записей из кэша цен")
    except:
        pass

def save_price_cache():
    try:
        with open(PRICE_CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(PRICE_CACHE, f)
    except:
        pass

def get_realistic_headers():
    user_agents = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0',
    ]
    return {
        'User-Agent': random.choice(user_agents),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8',
    }

def search_yandex_prices(product_name):
    """Ищет минимальную цену на товар. Медленно но надёжно."""
    global SEARCH_COUNT
    
    if SEARCH_COUNT >= MAX_SEARCHES_PER_SESSION:
        print(f"  ⚠️ Лимит запросов ({MAX_SEARCHES_PER_SESSION})")
        return None
    
    cache_key = product_name.lower().strip()[:50]
    if cache_key in PRICE_CACHE:
        cached = PRICE_CACHE[cache_key]
        if time.time() - cached.get('time', 0) < 86400:  # 24 часа
            print(f"  💾 Кэш: {cached['prices']['min']} ₽")
            return cached.get('prices')
    
    SEARCH_COUNT += 1
    
    # Чистим запрос от мусора (ОКПД, количества, лишние слова)
    clean_query = re.sub(r'[^\w\sа-яА-Я0-9-]', '', product_name)[:80]
    clean_query = clean_query.split('  ')[0].split('(')[0].strip()
    
    # Убираем стандартные слова
    for word in ['поставка', 'товар', 'услуга', 'работа', 'выполнение']:
        clean_query = clean_query.replace(word, '')
    
    url = f"https://yandex.ru/search/?text={quote(clean_query)}+цена+купить+недорого&lr=213"
    
    headers = get_realistic_headers()
    
    try:
        # 1. Сначала заходим на главную для cookies
        time.sleep(random.uniform(8, 12))  # Увеличенная задержка
        SEARCH_SESSION.get('https://yandex.ru', headers=headers, timeout=15)
        
        # 2. Поисковый запрос
        time.sleep(random.uniform(5, 8))  # Увеличенная задержка
        response = SEARCH_SESSION.get(url, headers=headers, timeout=20)
        
        print(f"  🔍 Яндекс: {response.status_code}")
        
        if response.status_code != 200:
            print(f"  ❌ Ошибка HTTP {response.status_code}")
            return None
        
        # Проверка на капчу
        if 'captcha' in response.text.lower() or 'robot' in response.text.lower():
            print(f"  ⚠️ Капча/робот")
            return None
        
        # Ищем цены (больше совпадений)
        prices = re.findall(r'([\d\s,]+)\s*(?:₽|руб|RUB)', response.text, re.IGNORECASE)
        
        price_nums = []
        for p in prices[:80]:  # Больше совпадений
            try:
                num_str = p.replace(' ', '').replace(',', '')
                if num_str.isdigit():
                    num = int(num_str)
                    # Фильтр адекватных цен (100 - 1 000 000)
                    if 100 < num < 1000000:
                        price_nums.append(num)
            except:
                pass
        
        if price_nums:
            result = {
                'min': min(price_nums),
                'max': max(price_nums),
                'avg': sum(price_nums) // len(price_nums),
                'found': len(price_nums)
            }
            PRICE_CACHE[cache_key] = {'prices': result, 'time': time.time()}
            save_price_cache()
            print(f"  ✅ Найдено {len(price_nums)} цен: {result['min']:,} - {result['max']:,} ₽")
            return result
        else:
            print(f"  ⚠️ Цен не найдено")
            return None
        
    except requests.exceptions.RequestException as e:
        print(f"  ❌ Ошибка запроса: {e}")
        return None
    except Exception as e:
        print(f"  ❌ Ошибка: {e}")
        return None

def get_file_content(file_path):
    """Извлекает текст из файла с приоритетом на важные данные"""
    if not os.path.exists(file_path):
        print(f"  ❌ Файл не найден: {file_path}")
        return ""
    
    file_size = os.path.getsize(file_path)
    if file_size == 0:
        return ""
    
    print(f"  📁 Файл: {os.path.basename(file_path)[:50]} ({file_size} байт)")
    
    # Определяем расширение по имени или по содержимому
    file_ext = ''
    file_path_lower = file_path.lower()
    if file_path_lower.endswith('.docx'): file_ext = 'docx'
    elif file_path_lower.endswith('.doc'): file_ext = 'doc'
    elif file_path_lower.endswith('.xlsx'): file_ext = 'xlsx'
    elif file_path_lower.endswith('.xls'): file_ext = 'xls'
    elif file_path_lower.endswith('.zip'): file_ext = 'zip'
    elif file_path_lower.endswith('.txt'): file_ext = 'txt'
    elif file_path_lower.endswith('.pdf'): file_ext = 'pdf'
    elif file_path_lower.endswith('.xml'): file_ext = 'xml'
    else:
        # Пытаемся определить по магическим байтам
        try:
            with open(file_path, 'rb') as f:
                header = f.read(8)
                if header[:2] == b'PK':  # ZIP/DOCX/XLSX
                    file_ext = 'zip'
                elif header[:8] == b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1':  # DOC/XLS
                    file_ext = 'doc'
                elif header[:4] == b'%PDF':  # PDF
                    file_ext = 'pdf'
        except:
            pass
    
    print(f"  🏷️ Расширение: {file_ext or 'не определено'}")
    
    try:
        if file_ext == 'docx':
            doc = Document(file_path)
            full_text = []
            for p in doc.paragraphs:
                text = p.text.strip()
                if text:
                    full_text.append(text)
            
            print(f"  📄 Абзацев: {len(full_text)}")
            
            important = []
            keywords = ['срок', 'оплата', 'штраф', 'неустойк', 'гаранти', 'адрес', 'поставк', 'услов', 'тз', 'техническ', 'характерист', 'модель', 'артикул']
            for para in doc.paragraphs:
                text = para.text.strip()
                if any(kw in text.lower() for kw in keywords):
                    important.append(f"[ВАЖНО] {text}")
            
            result = "\n".join(full_text[:150])
            if important:
                result += "\n\n=== КРИТИЧЕСКИ ВАЖНО ===\n" + "\n".join(important[:30])
            
            print(f"  ✅ Извлечено: {len(result)} симв.")
            return result
            
        elif file_ext == 'xlsx':
            wb = load_workbook(filename=file_path, read_only=True, data_only=True)
            all_text = []
            for sheet in wb.worksheets[:10]:
                all_text.append(f"\n=== {sheet.title} ===\n")
                for row in sheet.iter_rows(values_only=True):
                    row_text = ' | '.join([str(cell) for cell in row if cell is not None])
                    if len(row_text) > 3:
                        all_text.append(row_text)
            result = "\n".join(all_text[:300])
            print(f"  📊 Извлечено: {len(result)} симв.")
            return result
            
        elif file_ext == 'txt' or file_ext == 'xml' or not file_ext:
            # Читаем как текст (включая XML, HTML и файлы без расширения)
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                result = f.read()[:15000]
                # Если это XML, извлекаем текст
                if file_ext == 'xml' or (not file_ext and '<' in result):
                    import re
                    text_content = re.sub(r'<[^>]+>', '', result)  # Удаляем теги
                    if text_content.strip():
                        result = text_content
                        print(f"  📄 XML текст: {len(result)} симв.")
                print(f"  📃 Извлечено: {len(result)} симв.")
                return result
        
        elif file_ext == 'zip':
            # Распаковываем и читаем ВСЕ файлы
            result = ""
            try:
                extract_dir = os.path.join(TEMP_DIR, f"zip_extract_{os.path.basename(file_path)}")
                os.makedirs(extract_dir, exist_ok=True)
                
                with zipfile.ZipFile(file_path, 'r') as z:
                    print(f"  📦 Распаковываем {len(z.namelist())} файлов...")
                    
                    # Проверяем это DOCX?
                    is_docx = any(n.startswith('word/') for n in z.namelist())
                    
                    if is_docx:
                        # Это DOCX - извлекаем и читаем через python-docx
                        docx_path = os.path.join(extract_dir, "document.docx")
                        with open(docx_path, 'wb') as f:
                            f.write(open(file_path, 'rb').read())
                        
                        print(f"  📄 Читаем как DOCX...")
                        try:
                            doc = Document(docx_path)
                            
                            # Извлекаем текст из параграфов
                            for p in doc.paragraphs:
                                if p.text.strip():
                                    result += p.text + "\n"
                            
                            # Извлекаем текст из таблиц (там часто товары!)
                            print(f"  📊 Таблиц: {len(doc.tables)}")
                            for i, table in enumerate(doc.tables):
                                result += f"\n=== ТАБЛИЦА {i+1} ===\n"
                                for row in table.rows:
                                    row_text = ' | '.join([cell.text.strip() for cell in row.cells if cell.text.strip()])
                                    if row_text:
                                        result += row_text + "\n"
                            
                            print(f"  ✅ Из DOCX извлечено: {len(result)} симв.")
                        except Exception as e:
                            print(f"  ❌ Ошибка DOCX: {e}")
                            import traceback
                            traceback.print_exc()
                    else:
                        # Это обычный ZIP - читаем все файлы
                        for extracted in z.namelist():
                            ext_path = os.path.join(extract_dir, extracted)
                            if not extracted.endswith('/'):
                                z.extract(extracted, extract_dir)
                                print(f"    📄 {extracted[:50]}...")
                                result += f"\n--- {extracted} ---\n"
                                result += get_file_content(ext_path)
                
                if not result:
                    print(f"  ⚠️ ZIP пуст")
                return result
            except Exception as e:
                print(f"  ❌ Ошибка ZIP: {e}")
                return ""
            
    except Exception as e:
        print(f"  ❌ Ошибка чтения: {e}")
        import traceback
        traceback.print_exc()
    return ""

def download_file(url, dest_path):
    try:
        print(f"    🌐 Загрузка: {url[:80]}...")
        headers = {'User-Agent': 'Mozilla/5.0'}
        r = requests.get(url, headers=headers, timeout=15, allow_redirects=True)
        
        print(f"    📥 Статус: {r.status_code}, Размер: {len(r.content)} байт")
        
        # Определяем расширение по Content-Type
        content_type = r.headers.get('Content-Type', '').lower()
        file_ext = ''
        if 'word' in content_type or 'docx' in content_type:
            file_ext = '.docx'
        elif 'excel' in content_type or 'xlsx' in content_type:
            file_ext = '.xlsx'
        elif 'zip' in content_type:
            file_ext = '.zip'
        elif 'pdf' in content_type:
            file_ext = '.pdf'
        elif 'text' in content_type:
            file_ext = '.txt'
        
        print(f"    📋 Content-Type: {content_type or 'не определено'} → Расширение: {file_ext or 'не определено'}")
        
        # Добавляем расширение если нет
        if file_ext and not dest_path.endswith(file_ext):
            dest_path += file_ext
            print(f"    🏷️ Добавлено расширение: {dest_path}")
        
        with open(dest_path, 'wb') as f:
            f.write(r.content)
        
        # Проверяем что скачалось
        if os.path.getsize(dest_path) > 0:
            print(f"    ✅ Сохранено: {dest_path[:80]} ({os.path.getsize(dest_path)} байт)")
            return True, dest_path, file_ext
        else:
            print(f"    ❌ Пустой файл")
            return False, dest_path, ''
    except Exception as e:
        print(f"    ❌ Ошибка загрузки: {e}")
        return False, dest_path, ''

@app.route('/analyze', methods=['POST', 'OPTIONS'])
def analyze():
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add('Access-Control-Allow-Headers', "*")
        response.headers.add('Access-Control-Allow-Methods', "*")
        return response

    try:
        data = request.json
        docs = data.get('documents', [])
        tender_title = data.get('title', 'Без названия')
        tender_items = data.get('items', '')
        pageContent = data.get('pageContent', '')
        financials = data.get('financials', {})
        
        print(f"\n🚀 {tender_title[:50]}...")
        print(f"📄 Страница: {len(pageContent)} симв., Файлов: {len(docs)}")
        
        # === 1. Извлекаем НМЦК ===
        nmck_val = 0
        nmck_raw = financials.get('nmck', '')

        # Пробуем разные форматы
        if nmck_raw:
            nmck_clean = str(nmck_raw).replace('\xa0', ' ')
            # Ищем число с учётом тысяч/миллионов
            nmck_match = re.search(r'([\d\s,.]+)\s*(тыс\.?|млн\.?)?', nmck_clean, re.IGNORECASE)
            if nmck_match:
                num_part = nmck_match.group(1).replace(' ', '')  # 10 714,00 → 10714,00
                
                # Проверяем есть ли "тыс" или "млн"
                multiplier = 1
                if nmck_match.group(2):
                    mult = nmck_match.group(2).lower()
                    if 'тыс' in mult: multiplier = 1000
                    elif 'млн' in mult: multiplier = 1000000
                
                # Если есть запятая/точка — это десятичное число
                if ',' in num_part or '.' in num_part:
                    try:
                        num_part = num_part.replace(',', '.')
                        nmck_val = int(float(num_part) * multiplier)
                    except:
                        pass
                else:
                    # Целое число
                    try:
                        nmck_val = int(num_part) * multiplier
                    except:
                        pass
        
        # Если не нашли, ищем в pageContent
        if nmck_val == 0 and pageContent:
            patterns = [
                (r'цена\s+контракта[:\s\-]*([\d\s,.]+)\s*(тыс\.?|млн\.?)?\s*(?:₽|руб)', "Цена контракта"),
                (r'нмцк[:\s\-]*([\d\s,.]+)\s*(тыс\.?|млн\.?)?\s*(?:₽|руб)', "НМЦК"),
                (r'([\d\s,.]{3,})\s*(тыс\.?|млн\.?)?\s*(?:₽|руб)', "Цена"),
            ]
            for pattern, name in patterns:
                m = re.search(pattern, pageContent, re.IGNORECASE)
                if m:
                    num_part = m.group(1).replace(' ', '').replace(',', '.')
                    multiplier = 1
                    if m.group(2):
                        mult = m.group(2).lower()
                        if 'тыс' in mult: multiplier = 1000
                        elif 'млн' in mult: multiplier = 1000000
                    try:
                        nmck_val = int(float(num_part) * multiplier)
                        print(f"💰 Найдено {name}: {nmck_val} ₽")
                        break
                    except:
                        pass
        
        # === 2. Обеспечение ===
        ensure_bid_num = 0
        ensure_contract_num = 0
        
        ensure_bid = financials.get('ensure_bid', '0')
        ensure_contract = financials.get('ensure_contract', '0')
        
        if ensure_bid:
            ensure_clean = str(ensure_bid).replace('\xa0', ' ').replace(',', '.')
            m = re.search(r'([\d.]+)\s*%', ensure_clean)
            if m:
                ensure_bid_num = nmck_val * float(m.group(1)) / 100
        
        if ensure_contract:
            ensure_clean = str(ensure_contract).replace('\xa0', ' ').replace(',', '.')
            m = re.search(r'([\d.]+)\s*%', ensure_clean)
            if m:
                ensure_contract_num = nmck_val * float(m.group(1)) / 100
        
        # === 3. Скачиваем и анализируем документы ===
        all_doc_text = ""
        downloaded_files = []

        print(f"\n📎 Начинаем загрузку {len(docs[:5])} файлов...")
        print(f"   Список файлов: {[d['name'][:40] for d in docs[:5]]}")
        
        for i, doc in enumerate(docs[:5]):
            url = doc['url']
            name = doc['name']
            print(f"  [{i+1}] {name[:60]}...")
            print(f"      URL: {url[:100]}...")

            safe_name = re.sub(r'[<>:"/\\|?*]', '_', name)[:100]
            file_path = os.path.join(TEMP_DIR, safe_name)

            # Скачиваем файл
            success, file_path, file_ext = download_file(url, file_path)
            
            if success:
                downloaded_files.append(file_path)
                print(f"  📁 Расширение: {file_ext or 'не определено'}")

                if file_ext == '.zip' or name.lower().endswith('.zip'):
                    extract_dir = os.path.join(TEMP_DIR, f"extract_{i}")
                    os.makedirs(extract_dir, exist_ok=True)
                    try:
                        with zipfile.ZipFile(file_path, 'r') as z:
                            print(f"  📦 Распаковываем архив ({len(z.namelist())} файлов)...")
                            for extracted in z.namelist()[:15]:
                                ext_path = os.path.join(extract_dir, extracted)
                                if os.path.isfile(ext_path):
                                    print(f"    📄 {extracted[:50]}...")
                                    all_doc_text += f"\n--- {extracted} ---\n"
                                    all_doc_text += get_file_content(ext_path)
                    except Exception as e:
                        print(f"  ❌ Ошибка распаковки: {e}")
                        import traceback
                        traceback.print_exc()
                else:
                    # Читаем файл
                    print(f"  📖 Читаем файл...")
                    file_content = get_file_content(file_path)
                    if file_content:
                        print(f"  ✅ Извлечено: {len(file_content)} симв.")
                        all_doc_text += f"\n=== {name} ===\n"
                        all_doc_text += file_content
                    else:
                        print(f"  ⚠️ Пустой файл или ошибка")
            else:
                print(f"  ❌ Не скачан")

        print(f"\n✅ Загружено файлов: {len(downloaded_files)}")
        print(f"📄 Всего текста из файлов: {len(all_doc_text)} симв.")
        
        # === 4. Ищем товары в документах (анализ характеристик) ===
        items_to_search = []
        
        print(f"\n🔍 Анализ документов на предметы закупки...")
        
        # Товары из таблицы на странице
        if tender_items:
            for line in tender_items.split('\n'):
                line = line.strip()
                if len(line) > 20 and '№' not in line and 'Наименование' not in line:
                    # Очищаем от лишних символов
                    clean_item = re.sub(r'[\d\s,]+₽', '', line).strip()
                    if clean_item and len(clean_item) > 20:
                        items_to_search.append(clean_item[:100])
        
        # Товары из документов - ищем КОНКРЕТНЫЕ названия и характеристики
        if all_doc_text:
            print(f"  📄 Анализируем {len(all_doc_text)} симв. текста...")
            
            # 1. Ищем строки с техническими характеристиками
            tech_keywords = [
                'память', 'процессор', 'монитор', 'диагональ', 'разрешение', 
                'мощность', 'напряжение', 'частота', 'скорость', 'объем',
                'GB', 'MB', 'TB', 'KB', 'Гц', 'MHz', 'GHz', 'Вт', 'V', 'А',
                'мм', 'см', 'кг', 'л', 'шт', 'комплект', 'набор',
                'Core i', 'Ryzen', 'Xeon', 'GTX', 'RTX', 'Radeon',
                'EcoTank', 'LaserJet', 'InkTank', 'ThinkPad', 'ProBook',
                'TUF', 'ROG', 'AORUS', 'Gaming', 'Ultra', 'Pro', 'Plus', 'Max'
            ]
            
            # Исключаем шаблонные фразы
            exclude_patterns = [
                r'^[А-Я][а-я]+\s+[А-Я]\.[А-Я]\.?',  # Имена (Иванов И.И.)
                r'^(Предмет|Цена|Заказчик|Поставщик|Контракт|Условия|Срок|Оплата)',
                r'^(Российской|Муниципальный|Государственный|Федеральный)',
                r'^(бесплатно|безвозмездно|некоммерческий|конфиденциально)',
                r'^(город|улица|дом|офис|помещение|адрес)',
                r'^(не позднее|в течение|до|с момента|после)',
            ]
            
            for line in all_doc_text.split('\n'):
                line = line.strip()
                
                # Пропускаем короткие и слишком длинные
                if len(line) < 20 or len(line) > 300:
                    continue
                
                # Пропускаем шаблоны
                if any(re.match(p, line, re.IGNORECASE) for p in exclude_patterns):
                    continue
                
                # Ищем строки с техническими характеристиками
                has_tech = any(kw.lower() in line.lower() for kw in tech_keywords)
                
                # ИЛИ ищем названия товаров с моделями
                has_model = bool(re.search(r'[А-Я][а-я]+\s+(?:[A-Z][A-Za-z0-9\-]+){1,3}', line))
                
                if has_tech or has_model:
                    # Очищаем от лишних символов
                    clean_line = re.sub(r'\s+', ' ', line).strip()
                    if clean_line and len(clean_line) > 20:
                        items_to_search.append(clean_line[:100])
            
            # 2. Ищем конкретные модели товаров
            product_patterns = [
                # Бренды + модели
                r'((?:ASUS|Acer|HP|Dell|Lenovo|Canon|Epson|Brother|Samsung|LG|Sony|Philips)\s+(?:[A-Z][A-Za-z0-9\-]{2,30}))',
                # Категории + описание
                r'((?:монитор|компьютер|ноутбук|принтер|МФУ|сканер|планшет|сервер|источник\s+питания)[\s\w\-]{10,80})',
                # Технические устройства
                r'((?:системный\s+блок|блок\s+питания|видеокарта|процессор|оперативная\s+память|жесткий\s+диск|SSD|IPS|TN|VA)[\s\w\-]{10,80})',
            ]
            
            for pattern in product_patterns:
                matches = re.findall(pattern, all_doc_text[:15000], re.IGNORECASE)
                for match in matches[:10]:
                    clean_match = re.sub(r'\s+', ' ', match).strip()
                    if len(clean_match) > 20 and len(clean_match) < 150:
                        items_to_search.append(clean_match[:100])
        
        # Убираем дубликаты и слишком короткие
        items_to_search = list(set([i.strip() for i in items_to_search if len(i.strip()) > 20]))[:15]
        
        print(f"✅ Найдено предметов закупки: {len(items_to_search)}")
        for i, item in enumerate(items_to_search[:10], 1):
            print(f"   [{i}] {item[:70]}...")
        
        # === 5. Ищем цены в Яндексе ===
        price_info = ""
        total_buy = 0
        
        for item in items_to_search[:10]:  # Максимум 10 товаров
            print(f"\n  🔎 Поиск: {item[:60]}...")
            prices = search_yandex_prices(item)
            if prices:
                item_price = prices['min']
                search_link = f"https://yandex.ru/search/?text={quote(item[:50])}+купить+недорого"
                price_info += f"- {item[:70]}: **{item_price:,} ₽** (мин из {prices['found']}) | [Искать]({search_link})\n"
                total_buy += item_price
                print(f"  ✅ Цена: {item_price:,} ₽ (найдено {prices['found']})")
            else:
                price_info += f"- {item[:70]}: Требуется поиск цен\n"
                print(f"  ⚠️ Не найдено")
        
        if not price_info:
            print("\n⚠️ Цены не найдены, используем данные со страницы")
        
        # === 6. Расчеты ===
        total_expenses = total_buy + ensure_bid_num + ensure_contract_num
        profit_before_tax = nmck_val - total_expenses if nmck_val > 0 else 0
        tax = profit_before_tax * 0.15 if profit_before_tax > 0 else 0
        net_profit = nmck_val - total_expenses - tax
        
        print(f"💰 НМЦК: {nmck_val}, Закуп: {total_buy}, Обеспечение: {ensure_bid_num+ensure_contract_num}, Налог: {tax}, Чистыми: {net_profit}")
        
        # === 7. AI Анализ с приоритетом на документы ===
        doc_status = f"{len(all_doc_text)} симв." if all_doc_text else "НЕТ"
        print(f"\n🤖 AI Анализ (документы: {doc_status})...")
        
        prompt = f"""Ты — эксперт по тендерам. У ТЕБЯ ЕСТЬ ДОСТУП К ДОКУМЕНТАМ (.docx, .xlsx, .txt).

=== ДОКУМЕНТЫ ТЕНДЕРА (изучи внимательно!) ===
{all_doc_text[:15000] if all_doc_text and len(all_doc_text) > 100 else "НЕТ ДОКУМЕНТОВ (файлы не загружены или пустые)"}

=== СТРАНИЦА ТЕНДЕРА ===
{pageContent[:5000]}

=== ТОВАРЫ ИЗ ЗАЯВКИ ===
{tender_items[:2000]}

=== НАЙДЕННЫЕ ЦЕНЫ (Яндекс) ===
{price_info if price_info else "Требуется поиск"}

=== ФИНАНСЫ ===
НМЦК: {nmck_val:,} ₽
Закупка: {total_buy:,} ₽
Обеспечение: {ensure_bid_num + ensure_contract_num:,} ₽
Налог УСН 15%: {tax:,} ₽
Чистыми: {net_profit:,} ₽

=== ЗАДАЧА ===
1. Найди в ДОКУМЕНТАХ (.docx, .xlsx):
   - ПРЕДМЕТЫ ЗАКУПКИ (что именно покупают - названия, модели, количества)
   - АДРЕС доставки (город, улица)
   - СРОКИ поставки (конкретная дата или дней)
   - УСЛОВИЯ оплаты (аванс %, дни на оплату)
   - ШТРАФЫ и неустойки (проценты, суммы)
   - ТРЕБОВАНИЯ к товару (характеристики из ТЗ)
   - ГАРАНТИЯ (срок)

2. Если предметов закупки нет в документах — пиши "Предметы закупки не найдены в документах"

3. НЕ пиши стандартные пункты из ГК РФ

=== ФОРМАТ (КОМПАКТНО, БЕЗ ВОДЫ) ===

📍 ДОСТАВКА: [Город, адрес если есть] | Логистика: [+3% / Нет]

📋 КРИТИЧЕСКИ ВАЖНО (из документов):
- Предметы: [названия товаров с характеристиками]
- Сроки: [конкретная дата / дней]
- Оплата: [аванс % / дней на оплату]
- Штрафы: [конкретные % или суммы]
- Требования: [ключевые характеристики из ТЗ]
- Гарантия: [мес/лет]

ТОВАРЫ:
{price_info if price_info else "Требуется ручной поиск цен"}

✅ ИТОГ: Чистыми {net_profit:,} ₽ (с учётом всех расходов)"""

        completion = client.chat.completions.create(
            model="openai/gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=800
        )
        ai_msg = completion.choices[0].message.content
        
        # === 8. Логистика из AI ответа ===
        result_data = {
            'nmc': nmck_val,
            'buy': total_buy,
            'ensure': ensure_bid_num + ensure_contract_num,
            'logistics': 0,
            'tax': tax,
            'net_profit': net_profit
        }
        
        if '+3%' in ai_msg or 'Логистика: +3%' in ai_msg:
            logistics = nmck_val * 0.03
            result_data['logistics'] = logistics
            result_data['net_profit'] = net_profit - logistics
        
        return jsonify({
            "status": "success", 
            "message": ai_msg,
            "financials": result_data
        })
        
    except Exception as e:
        print(f"❌ {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(e)})

@app.route('/followup', methods=['POST', 'OPTIONS'])
def followup():
    if request.method == 'OPTIONS':
        response = make_response()
        response.headers.add("Access-Control-Allow-Origin", "*")
        response.headers.add('Access-Control-Allow-Headers', "*")
        response.headers.add('Access-Control-Allow-Methods', "*")
        return response

    try:
        data = request.json
        question = data.get('question', '')
        history = data.get('history', [])
        
        messages = [{"role": "system", "content": "Ты — эксперт по тендерам. Отвечай кратко."}]
        for msg in history[-5:]:
            messages.append(msg)
        messages.append({"role": "user", "content": question})

        completion = client.chat.completions.create(
            model="openai/gpt-4o-mini",
            messages=messages,
            max_tokens=400
        )
        ai_msg = completion.choices[0].message.content
        
        return jsonify({"status": "success", "message": ai_msg})
        
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=False)
