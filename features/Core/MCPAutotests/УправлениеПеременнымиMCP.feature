# language: ru
# encoding: utf-8

@uf-part2
@mcp
@mcp-noclient
@IgnoreOnWeb
@IgnoreOnOFBuilds

// Проверки типов значений manage_variables (issue #2892).
// В схеме инструмента value описан как объединение string/number/boolean,
// а обработчик сохраняет native-тип без приведения к строке.
// Режим "Выполнить" меняет только контекст переменных сценария: имена
// уникальны для этой фичи, клиент тестирования не требуется.
// Сценарии-отказы тоже идут в режиме "Выполнить": обработчик проверяет
// value и format до записи в контекст, поэтому невалидный вызов ничего не меняет.
// Локальный контекст очищается движком перед следующим сценарием,
// поэтому отдельная очистка переменных не нужна.

Функционал: MCP-инструмент manage_variables: типы значений

	Контекст:
		Дано я подготавливаю тестовый транспорт MCP

	@mcp-variables
	Сценарий: set сохраняет число
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Число | string |
			| value | 2 | number |
		Тогда MCP-инструмент вернул успешный ответ
		И ответ MCP-инструмента содержит "Значение: 2"
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Число | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "found" равно "true"
		И в JSON-ответе MCP-инструмента поле "name" равно "ТестMCP2892_Число"
		И в JSON-ответе MCP-инструмента поле "value" равно "2"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "number"
		И в JSON-ответе MCP-инструмента поле "type" равно "number"
		И в JSON-ответе MCP-инструмента поле "context" равно "$var$"
		И в JSON-ответе MCP-инструмента поле "masked" равно "false"

	@mcp-variables
	Сценарий: set сохраняет булево false
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Булево | string |
			| value | false | boolean |
		Тогда MCP-инструмент вернул успешный ответ
		И ответ MCP-инструмента содержит "Значение: нет"
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Булево | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "value" равно "false"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "boolean"
		И в JSON-ответе MCP-инструмента поле "type" равно "boolean"

	@mcp-variables
	Сценарий: set сохраняет число строкой
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_ЧислоСтрокой | string |
			| value | 2 | string |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_ЧислоСтрокой | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "value" равно "2"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "string"
		И в JSON-ответе MCP-инструмента поле "type" равно "string"

	@mcp-variables
	Сценарий: set сохраняет булево строкой
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_БулевоСтрокой | string |
			| value | false | string |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_БулевоСтрокой | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "value" равно "false"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "string"
		И в JSON-ответе MCP-инструмента поле "type" равно "string"

	@mcp-variables
	Сценарий: set сохраняет пустую строку
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_ПустаяСтрока | string |
			| value |  | string |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_ПустаяСтрока | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "string"
		И в JSON-ответе MCP-инструмента поле "type" равно "string"

	@mcp-variables
	Сценарий: set сохраняет ноль
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Ноль | string |
			| value | 0 | number |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Ноль | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "value" равно "0"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "number"
		И в JSON-ответе MCP-инструмента поле "type" равно "number"

	@mcp-variables
	Сценарий: set сохраняет дробное число
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Дробь | string |
			| value | 2.5 | number |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Дробь | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "value" равно "2.5"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "number"
		И в JSON-ответе MCP-инструмента поле "type" равно "number"

	@mcp-variables
	Сценарий: set отвергает null
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Null | string |
			| value |  | null |
		Тогда MCP-инструмент вернул ошибку "INVALID_PARAMS"
		И MCP-инструмент вернул ошибку "INVALID_PARAMS" с текстом, содержащим "null"

	@mcp-variables
	Сценарий: set отвергает отсутствие value
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_БезЗначения | string |
		Тогда MCP-инструмент вернул ошибку "INVALID_PARAMS"
		И MCP-инструмент вернул ошибку "INVALID_PARAMS" с текстом, содержащим "value обязателен"

	@mcp-variables
	Сценарий: set отвергает массив
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Массив | string |
			| value |  | array |
		Тогда MCP-инструмент вернул ошибку "INVALID_PARAMS"
		И MCP-инструмент вернул ошибку "INVALID_PARAMS" с текстом, содержащим "должен быть строкой"

	@mcp-variables
	Сценарий: set отвергает дату
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Дата | string |
			| value |  | date |
		Тогда MCP-инструмент вернул ошибку "INVALID_PARAMS"
		И MCP-инструмент вернул ошибку "INVALID_PARAMS" с текстом, содержащим "должен быть строкой"

	@mcp-variables
	Сценарий: get format=json сообщает об отсутствии переменной
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_НетТакой | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "found" равно "false"
		И в JSON-ответе MCP-инструмента поле "name" равно "ТестMCP2892_НетТакой"
		И в JSON-ответе MCP-инструмента поле "value" имеет тип "null"
		И в JSON-ответе MCP-инструмента поле "type" равно "null"
		И в JSON-ответе MCP-инструмента поле "context" равно "$var$"

	@mcp-variables
	Сценарий: get отвергает неизвестный format
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Формат | string |
			| format | yaml | string |
		Тогда MCP-инструмент вернул ошибку "INVALID_PARAMS"
		И MCP-инструмент вернул ошибку "INVALID_PARAMS" с текстом, содержащим "Неизвестный формат"

	@mcp-variables
	Сценарий: get по умолчанию возвращает markdown
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Markdown | string |
			| value | true | boolean |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Markdown | string |
		Тогда MCP-инструмент вернул успешный ответ
		И ответ MCP-инструмента содержит "# Переменная:"
		И ответ MCP-инструмента содержит "Значение: да"

	@mcp-variables
	Сценарий: get format=json возвращает список переменных
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Список | string |
			| value | 7 | number |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "total" имеет тип "number"
		И в JSON-ответе MCP-инструмента поле "variables" имеет тип "array"
		И в JSON-ответе MCP-инструмента поле "variables.0" имеет тип "object"
		И в JSON-ответе MCP-инструмента поле "variables.0.name" имеет тип "string"
		И в JSON-ответе MCP-инструмента поле "variables.0.type" имеет тип "string"
		И ответ MCP-инструмента содержит "ТестMCP2892_Список"

	@mcp-variables
	Сценарий: get format=json сообщает о переменной в другом контексте
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | set | string |
			| name | ТестMCP2892_Глобальная | string |
			| value | 5 | number |
			| is_global | true | boolean |
		Тогда MCP-инструмент вернул успешный ответ
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | get | string |
			| name | ТестMCP2892_Глобальная | string |
			| format | json | string |
		Тогда MCP-инструмент вернул успешный ответ
		И в JSON-ответе MCP-инструмента поле "found" равно "false"
		И в JSON-ответе MCP-инструмента поле "context" равно "$var$"
		И в JSON-ответе MCP-инструмента поле "other_context" равно "$$var$$"
		Когда я вызываю MCP-инструмент "manage_variables" в режиме "Выполнить" с параметрами
			| Имя | Значение | Тип |
			| action | delete | string |
			| name | ТестMCP2892_Глобальная | string |
			| is_global | true | boolean |
		Тогда MCP-инструмент вернул успешный ответ
