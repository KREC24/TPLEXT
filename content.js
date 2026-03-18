(function() {
    // Создаем кнопку
    if (document.getElementById('ai-analyze-btn')) return;
    const btn = document.createElement('button');
    btn.id = 'ai-analyze-btn';
    btn.innerText = '🚀 АНАЛИТИКА AI';
    btn.style.cssText = `
        position: fixed !important; bottom: 30px !important; right: 30px !important;
        background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%) !important;
        color: white !important; border: none !important; padding: 14px 24px !important;
        border-radius: 50px !important; font-weight: bold !important; cursor: pointer !important;
        z-index: 1000000 !important; box-shadow: 0 5px 20px rgba(0,0,0,0.4) !important;
    `;
    btn.onclick = startAnalysis;
    document.body.appendChild(btn);

    let aiConversationHistory = [];

    function showResultModal(content) {
        const old = document.getElementById('ai-result-modal');
        if (old) old.remove();

        const modal = document.createElement('div');
        modal.id = 'ai-result-modal';
        modal.style.cssText = `
            position: fixed;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            width: min(900px, 90vw);
            max-height: 85vh;
            background: white;
            border-radius: 12px;
            box-shadow: 0 10px 50px rgba(0,0,0,0.3);
            z-index: 1000001;
            display: flex;
            flex-direction: column;
        `;

        modal.innerHTML = `
            <div id="modal-header" style="
                padding: 15px 20px;
                background: linear-gradient(135deg, #4facfe 0%, #00f2fe 100%);
                color: white;
                border-radius: 12px 12px 0 0;
                display: flex;
                justify-content: space-between;
                align-items: center;
                cursor: grab;
                user-select: none;
            ">
                <strong style="font-size: 18px;">🚀 Анализ тендера</strong>
                <button id="modal-close-btn" style="
                    background: rgba(255,255,255,0.2);
                    border: none;
                    color: white;
                    width: 30px;
                    height: 30px;
                    border-radius: 50%;
                    cursor: pointer;
                    font-size: 18px;
                ">×</button>
            </div>
            
            <div id="progress-bar" style="
                padding: 8px 20px;
                background: #f0f0f0;
                border-bottom: 1px solid #e0e0e0;
                font-size: 11px;
                color: #666;
                display: flex;
                align-items: center;
                gap: 10px;
            ">
                <span id="progress-status">⏳ Ожидание...</span>
                <div style="flex:1; background:#e0e0e0; height:6px; border-radius:3px; overflow:hidden;">
                    <div id="progress-fill" style="
                        width: 0%;
                        height: 100%;
                        background: linear-gradient(90deg, #4facfe 0%, #00f2fe 100%);
                        transition: width 0.3s;
                    "></div>
                </div>
                <span id="progress-percent">0%</span>
            </div>
            
            <div id="modal-content" class="result-content" style="
                padding: 20px;
                overflow-y: auto;
                flex: 1;
                font-family: 'Segoe UI', Arial, sans-serif;
                font-size: 14px;
                line-height: 1.6;
                max-height: 60vh;
                background: white;
                color: #333;
            ">${content}</div>
            
            <div id="modal-footer" style="
                padding: 15px 20px;
                border-top: 1px solid #eee;
                display: flex;
                gap: 10px;
                align-items: center;
                background: #f8f9fa;
                border-radius: 0 0 12px 12px;
            ">
                <input type="text" id="followup-input" placeholder="Задайте уточняющий вопрос..." style="
                    flex: 1;
                    padding: 12px 15px;
                    border: 2px solid #e0e0e0;
                    border-radius: 8px;
                    font-size: 14px;
                    outline: none;
                ">
                <button id="send-question-btn" style="
                    padding: 12px 20px;
                    background: #4CAF50;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    cursor: pointer;
                    font-weight: bold;
                ">💬 Вопрос</button>
                <button id="copy-result-btn" style="
                    padding: 12px 20px;
                    background: #2196F3;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    cursor: pointer;
                    font-weight: bold;
                ">📋 Копировать</button>
            </div>
        `;
        document.body.appendChild(modal);

        // Вешаем обработчики
        document.getElementById('modal-close-btn').onclick = function() {
            document.getElementById('ai-result-modal').remove();
        };

        document.getElementById('copy-result-btn').onclick = function() {
            const content = document.getElementById('modal-content').innerText;
            navigator.clipboard.writeText(content).then(() => alert('✅ Скопировано!'));
        };

        document.getElementById('send-question-btn').onclick = function() {
            sendFollowUp();
        };

        document.getElementById('followup-input').onkeypress = function(e) {
            if (e.key === 'Enter') sendFollowUp();
        };

        // Перетаскивание
        makeDraggable(modal);
    }

    function updateProgress(status, percent) {
        const statusEl = document.getElementById('progress-status');
        const fillEl = document.getElementById('progress-fill');
        const percentEl = document.getElementById('progress-percent');
        
        if (statusEl) statusEl.textContent = status;
        if (fillEl) fillEl.style.width = percent + '%';
        if (percentEl) percentEl.textContent = percent + '%';
    }

    // Функция для создания компактного интерфейса с кнопками
    function renderTenderStats(data, importantInfo) {
        const nmc = data.nmc || 0;
        const buy = data.buy || 0;
        const ensure = data.ensure || 0;
        const logistics = data.logistics || 0;
        const tax = data.tax || 0;
        const net = data.net_profit || 0;
        
        // Парсим важную информацию из документов
        const delivery = importantInfo.match(/📍 ДОСТАВКА:\s*(.+)/)?.[1] || 'Не указано';
        const deadlines = importantInfo.match(/- Сроки:\s*(.+)/)?.[1] || '-';
        const payment = importantInfo.match(/- Оплата:\s*(.+)/)?.[1] || '-';
        const penalties = importantInfo.match(/- Штрафы:\s*(.+)/)?.[1] || '-';
        const requirements = importantInfo.match(/- Требования:\s*(.+)/)?.[1] || '-';
        const guarantee = importantInfo.match(/- Гарантия:\s*(.+)/)?.[1] || '-';
        
        // Форматируем числа с пробелами (10 714 000)
        const fmt = (num) => num.toLocaleString('ru-RU');
        
        return `
            <div style="font-family:sans-serif;font-size:13px;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);padding:12px;border-radius:8px;margin-bottom:12px;color:#fff;">
                <div style="display:grid;grid-template-columns:repeat(6,1fr);gap:6px;text-align:center;margin-bottom:10px;">
                    <div style="background:rgba(255,255,255,0.15);padding:6px;border-radius:4px;">
                        <div style="font-size:9px;opacity:0.9;">НМЦК</div>
                        <div style="font-weight:bold;font-size:12px;">${fmt(nmc)}</div>
                    </div>
                    <div style="background:rgba(255,255,255,0.15);padding:6px;border-radius:4px;">
                        <div style="font-size:9px;opacity:0.9;">Закуп</div>
                        <div style="font-weight:bold;font-size:12px;">${fmt(buy)}</div>
                    </div>
                    <div style="background:rgba(255,255,255,0.15);padding:6px;border-radius:4px;">
                        <div style="font-size:9px;opacity:0.9;">Обесп.</div>
                        <div style="font-weight:bold;font-size:12px;">${fmt(ensure)}</div>
                    </div>
                    <div style="background:rgba(255,255,255,0.15);padding:6px;border-radius:4px;">
                        <div style="font-size:9px;opacity:0.9;">Логист.</div>
                        <div style="font-weight:bold;font-size:12px;color:${logistics>0?'#f39c12':'#fff'}">${fmt(logistics)}</div>
                    </div>
                    <div style="background:rgba(255,255,255,0.15);padding:6px;border-radius:4px;">
                        <div style="font-size:9px;opacity:0.9;">Налог</div>
                        <div style="font-weight:bold;font-size:12px;">${fmt(tax)}</div>
                    </div>
                    <div style="background:rgba(255,255,255,0.25);padding:6px;border-radius:4px;">
                        <div style="font-size:9px;opacity:0.9;">Чистыми</div>
                        <div style="font-weight:bold;font-size:13px;color:${net>0?'#2ecc71':'#e74c3c'}">${fmt(net)}</div>
                    </div>
                </div>
                <div style="background:rgba(255,255,255,0.1);padding:10px;border-radius:6px;font-size:11px;">
                    <div style="margin-bottom:6px;font-size:12px;"><b>📍</b> ${delivery}</div>
                    <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:6px;">
                        <div><b>📅</b> ${deadlines}</div>
                        <div><b>💰</b> ${payment}</div>
                        <div><b>⚠️</b> ${penalties}</div>
                        <div><b>🛡️</b> ${guarantee}</div>
                    </div>
                    <div style="border-top:1px solid rgba(255,255,255,0.2);padding-top:6px;margin-top:6px;">
                        <div style="margin-bottom:3px;"><b>📋</b> ${requirements}</div>
                    </div>
                </div>
            </div>
        `;
    }

    window.updateTax = function() {}; // Заглушка, больше не используется

    function makeDraggable(element) {
        const header = document.getElementById('modal-header');
        if (!header) return;
        
        let isDragging = false;
        let startX, startY, initialLeft, initialTop;
        
        header.addEventListener('mousedown', function(e) {
            isDragging = true;
            startX = e.clientX;
            startY = e.clientY;
            const rect = element.getBoundingClientRect();
            initialLeft = rect.left;
            initialTop = rect.top;
            element.style.transform = 'none';
            document.addEventListener('mousemove', onMouseMove);
            document.addEventListener('mouseup', onMouseUp);
        });
        
        function onMouseMove(e) {
            if (!isDragging) return;
            const dx = e.clientX - startX;
            const dy = e.clientY - startY;
            element.style.left = (initialLeft + dx) + 'px';
            element.style.top = (initialTop + dy) + 'px';
        }
        
        function onMouseUp() {
            isDragging = false;
            document.removeEventListener('mousemove', onMouseMove);
            document.removeEventListener('mouseup', onMouseUp);
        }
    }

    async function sendFollowUp() {
        const input = document.getElementById('followup-input');
        const question = input.value.trim();
        if (!question) return;
        
        updateProgress("💬 Отправка вопроса AI...", 70);
        
        const modalContent = document.getElementById('modal-content');
        const userQ = document.createElement('div');
        userQ.style.cssText = 'background:#e3f2fd;padding:15px;border-radius:8px;margin:15px 0;border-left:4px solid #2196F3;';
        userQ.innerHTML = `<strong style="color:#1976D2;">👤 Вы:</strong><br>${question}`;
        modalContent.appendChild(userQ);
        
        aiConversationHistory.push({ role: 'user', content: question });
        input.value = '';
        
        const thinking = document.createElement('div');
        thinking.style.cssText = 'background:#f5f5f5;padding:15px;border-radius:8px;margin:15px 0;';
        thinking.innerHTML = '<em>🤖 AI думает...</em>';
        modalContent.appendChild(thinking);
        modalContent.scrollTop = modalContent.scrollHeight;
        
        updateProgress("🤖 AI генерирует ответ...", 75);
        
        try {
            const response = await fetch('http://127.0.0.1:5000/followup', {
                method: 'POST',
                mode: 'cors',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question, history: aiConversationHistory })
            });
            const result = await response.json();
            thinking.remove();
            
            const aiA = document.createElement('div');
            aiA.style.cssText = 'background:#f5f5f5;padding:15px;border-radius:8px;margin:15px 0;border-left:4px solid #4CAF50;';
            aiA.innerHTML = `<strong style="color:#4CAF50;">🤖 AI:</strong><br>${result.message.replace(/\n/g, '<br>')}`;
            modalContent.appendChild(aiA);
            
            aiConversationHistory.push({ role: 'assistant', content: result.message });
            modalContent.scrollTop = modalContent.scrollHeight;
            
            updateProgress("✅ Вопрос обработан", 100);
        } catch (e) {
            thinking.innerHTML = `<span style="color:red;">❌ Ошибка: ${e.message}</span>`;
            updateProgress("❌ Ошибка вопроса", 0);
        }
    }

    async function startAnalysis() {
        const startTime = Date.now();
        console.log("🔍 Запуск анализа...");
        
        updateProgress("📊 Сбор данных со страницы...", 5);
        
        const title = document.querySelector('h1')?.textContent?.trim() || document.title;
        const foundDocs = new Map();

        // Улучшенный поиск НМЦК на Тендерплане
        let nmcText = document.querySelector('.tender-header__price, .price-block__value, [class*="price"]')?.innerText || "0";
        
        // Парсим число: "107 140,00" → 107140, "10 714 000" → 10714000
        let nmc = 0;
        if (nmcText) {
            const clean = nmcText.replace(/\s/g, '').replace(',', '.');
            const match = clean.match(/([\d.]+)/);
            if (match) {
                nmc = parseFloat(match[1]);
            }
        }
        
        // ФИНАНСОВЫЕ данные - ищем везде
        const financials = { nmck: "", ensure_bid: "", ensure_contract: "", customer: "", dates: "" };
        
        updateProgress("💰 Поиск финансовых данных...", 10);
        
        // Ищем во ВСЁМ тексте страницы
        const allText = document.body.innerText;
        
        // Цена контракта / НМЦК - разные форматы
        const nmckPatterns = [
            /цена\s+контракта\s*[:\-]?\s*([\d\s,]+)\s*(?:₽|руб)/i,
            /нмцк\s*[:\-]?\s*([\d\s,]+)\s*(?:₽|руб)/i,
            /([\d\s,]{3,})\s*(?:₽|руб)/i
        ];
        
        for (const pattern of nmckPatterns) {
            const match = allText.match(pattern);
            if (match && !financials.nmck) {
                const numStr = match[1].replace(/\s/g, '').replace(',', '.');
                const num = parseFloat(numStr);
                if (num > 0) {
                    financials.nmck = num.toString();
                    console.log(`💰 Найдено НМЦК: ${financials.nmck}`);
                }
            }
        }
        
        // Если не нашли через паттерны, используем улучшенный поиск
        if (!financials.nmck && nmc > 0) {
            financials.nmck = nmc.toString();
            console.log(`💰 НМЦК из селектора: ${financials.nmck}`);
        }
        
        updateProgress("🔒 Поиск обеспечения заявки и контракта...", 15);
        
        // Обеспечение заявки
        const bidMatch = allText.match(/обеспечение\s+заявки\s*[:\-]?\s*([\d\s,]+(?:₽|руб|тыс)|\d+(?:\.\d+)?\s*%)/i);
        if (bidMatch) financials.ensure_bid = bidMatch[1].trim();
        
        // Обеспечение контракта
        const contractMatch = allText.match(/обеспечение\s+(?:контракта|исполнения)\s*[:\-]?\s*([\d\s,]+(?:₽|руб|тыс)|\d+(?:\.\d+)?\s*%)/i);
        if (contractMatch) financials.ensure_contract = contractMatch[1].trim();
        
        console.log("💰 Финансы:", financials);

        updateProgress("📋 Сбор товаров из таблицы...", 25);

        // ТОВАРЫ
        let tenderItems = "";
        const itemsTable = document.querySelector('table');
        if (itemsTable) {
            const rows = itemsTable.querySelectorAll('tr');
            rows.forEach(row => {
                const text = row.innerText.trim();
                if (text && text.length > 10 && !text.includes('№') && !text.includes('Наименование')) {
                    tenderItems += text + "\n";
                }
            });
        }

        updateProgress("🔓 Раскрытие скрытого текста...", 35);

        // Раскрываем "далее..."
        const expandButtons = document.querySelectorAll('.show-more, .expand, [class*="more"]');
        expandButtons.forEach(btn => btn.click());
        await new Promise(r => setTimeout(r, 500));

        updateProgress("📎 Поиск файлов и документов...", 45);

        // Файлы - расширенный поиск
        const fileExtensions = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.zip', '.sig'];
        const skipKeywords = ['обоснование', 'нмцк', 'нмц', 'расчет цены'];
        
        console.log("🔍 Ищем файлы на странице...");
        const allLinks = document.querySelectorAll('a[href]');
        console.log(`Всего ссылок: ${allLinks.length}`);

        allLinks.forEach(link => {
            const href = link.href.toLowerCase();
            const text = link.innerText.trim();
            const title = link.getAttribute('title') || "";

            // Пропускаем обоснование НМЦК
            const fullName = (text + ' ' + title).toLowerCase();
            if (skipKeywords.some(k => fullName.includes(k))) {
                console.log("⏭️ Пропущено (НМЦК):", text || href);
                return;
            }

            // Пропускаем fileviewer без API
            if (href.includes('/fileviewer?') && !href.includes('/api/documents/')) {
                return;
            }

            // Проверяем расширения и API
            const hasExtension = fileExtensions.some(ext => href.includes(ext) || text.toLowerCase().includes(ext));
            const isMedia = href.includes('/media/') || href.includes('download') || href.includes('/api/');

            if (hasExtension || isMedia) {
                console.log("📎 Найдено:", text || href);
                
                let domain = '';
                try { domain = new URL(href).hostname.toLowerCase(); } catch(e) { domain = href; }

                const isExternal = (domain.includes('rts-tender.ru') && !domain.includes('webapi')) ||
                                   domain.includes('zakupki.gov.ru') || domain.includes('sberbank-ast.ru');

                if (!isExternal && href.startsWith('http')) {
                    let name = text || title || href.split('/').pop();
                    if (name.length < 3) name = "Документ";
                    foundDocs.set(href, name.substring(0, 100));
                    console.log("✅ Добавлено:", name);
                } else {
                    console.log("⏭️ Пропущено (внешнее):", domain);
                }
            }
        });

        console.log(`📦 Всего файлов найдено: ${foundDocs.size}`);

        let finalDocs = Array.from(foundDocs).map(([url, name]) => ({ name, url }));
        const archiveDoc = finalDocs.find(d => d.url.includes('/archive'));
        if (archiveDoc) finalDocs = [archiveDoc];

        updateProgress("📦 Подготовка данных для отправки...", 55);

        aiConversationHistory = [];
        showResultModal('<div style="text-align:center;padding:60px;"><div style="font-size:64px;">⏳</div><div style="font-size:18px;margin-top:20px;">Анализирую тендер...</div><div style="color:#888;margin-top:10px;">Поиск цен в Яндекс, расчёт налогов</div></div>');

        updateProgress("🔍 Поиск цен в Яндекс...", 60);

        try {
            const response = await fetch('http://127.0.0.1:5000/analyze', {
                method: 'POST',
                mode: 'cors',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ 
                    title, 
                    documents: finalDocs,
                    items: tenderItems,
                    pageContent: allText.substring(0, 15000),
                    financials
                })
            });
            
            updateProgress("⏳ Обработка ответа от сервера...", 85);
            
            const result = await response.json();

            updateProgress("✨ Форматирование результата...", 95);

            // Используем финансовые данные прямо от сервера
            const fin = result.financials || {};
            
            // Парсим числа (на случай неразрывных пробелов)
            const parseNum = (val) => {
                if (!val) return 0;
                const clean = String(val).replace(/\xa0/g, ' ').replace(/,/g, '');
                // Удаляем ТОЛЬКО пробелы между цифрами (тысячи), но не точки
                const numStr = clean.replace(/(\d)\s+(\d)/g, '$1$2');
                const match = numStr.match(/[\d.]+/);
                return match ? parseFloat(match[0]) || 0 : 0;
            };
            
            // Создаём интерактивный блок с важной информацией
            const interactiveBlock = renderTenderStats({
                nmc: parseNum(fin.nmc),
                buy: parseNum(fin.buy),
                ensure: parseNum(fin.ensure),
                logistics: parseNum(fin.logistics),
                tax: parseNum(fin.tax),
                net_profit: parseNum(fin.net_profit)
            }, result.message);
            
            // Форматируем текст ответа
            let formatted = result.message
                .replace(/📍 ДОСТАВКА:.*/,'')
                .replace(/📋 КРИТИЧЕСКИ ВАЖНО.*/,'')
                .replace(/- Сроки:.*/g,'')
                .replace(/- Оплата:.*/g,'')
                .replace(/- Штрафы:.*/g,'')
                .replace(/- Требования:.*/g,'')
                .replace(/- Гарантия:.*/g,'')
                .replace(/^- (.+)$/gm, '<div style="margin:4px 0;padding-left:12px;font-size:13px;">• $1</div>')
                .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
                .replace(/\n/g, '<br>')
                .replace(/✅ ИТОГ:.*/,'');
            
            // Вставляем интерактивный блок в начало (без разрыва)
            formatted = `<div style="color:#2c3e50;line-height:1.5;font-size:13px;">${interactiveBlock}${formatted}</div>`;
            
            const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
            formatted += `<div style="margin-top:10px;padding:8px;background:#ecf0f1;border-radius:6px;font-size:11px;color:#7f8c8d;text-align:center;">⏱ ${elapsed} сек</div>`;
            
            aiConversationHistory.push({ role: 'assistant', content: result.message });
            showResultModal(formatted);
            
            updateProgress("✅ Анализ завершён!", 100);
            
        } catch (e) {
            updateProgress("❌ Ошибка анализа", 0);
            showResultModal(`<div style="color:red;">❌ Ошибка: ${e.message}</div>`);
        }
    }
})();
