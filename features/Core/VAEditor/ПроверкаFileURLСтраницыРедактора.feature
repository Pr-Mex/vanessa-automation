#language: ru
# encoding: utf-8

@uf-part4
@IgnoreOn82Builds
@IgnoreOnOFBuilds
@IgnoreOnUFSovm82Builds
@IgnoreOnWeb

@IgnoreOn836
@IgnoreOn837
@IgnoreOn838
@IgnoreOn839
@IgnoreOn8310
@IgnoreOn8311
@IgnoreOn8312
@IgnoreOn8313
@IgnoreOn8314
@IgnoreOn8315
@IgnoreOn8316

@ServerCodeCoverage

Функционал: Формирование URL страницы редактора

Сценарий: Путь к странице редактора преобразуется в file URL
	И я выполняю код встроенного языка
	"""bsl
		МодульРедактора = Ванесса.МодульРедакторТекста();
		Проверки = Новый Массив;
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"C:\Users\Администратор\AppData\Local\VAEditorCacheFiles\1.4.0.56\index.html",
			"file:///C:/Users/%D0%90%D0%B4%D0%BC%D0%B8%D0%BD%D0%B8%D1%81%D1%82%D1%80%D0%B0%D1%82%D0%BE%D1%80/AppData/Local/VAEditorCacheFiles/1.4.0.56/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"C:\Program Files\VA\index.html",
			"file:///C:/Program%20Files/VA/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"C:\Temp\100% #1\index.html",
			"file:///C:/Temp/100%25%20%231/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"\\server\share\VA\index.html",
			"file://server/share/VA/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"/home/user/VA/index.html",
			"file:///home/user/VA/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"C:\Users\é\中\index.html",
			"file:///C:/Users/%C3%A9/%E4%B8%AD/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"C:\Users\😀\index.html",
			"file:///C:/Users/%F0%9F%98%80/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"C:/Temp/VA/index.html",
			"file:///C:/Temp/VA/index.html"));
		Проверки.Добавить(Новый Структура("Путь, Ожидание",
			"/tmp/a?b/index.html",
			"file:///tmp/a%3Fb/index.html"));
		
		Для Каждого Проверка Из Проверки Цикл
			Фактический = МодульРедактора.ФайловыйURLСтраницыРедактора(Проверка.Путь);
			Если Фактический <> Проверка.Ожидание Тогда
				ВызватьИсключение Ванесса._СтрШаблон(
					"Неверный URL для пути <%1>: ожидалось <%2>, получено <%3>.",
					Проверка.Путь, Проверка.Ожидание, Фактический);
			КонецЕсли;
		КонецЦикла;
	"""
