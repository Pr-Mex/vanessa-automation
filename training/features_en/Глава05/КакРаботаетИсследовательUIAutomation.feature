# language: ru

@lessons

Функционал: Interactive help. UI Automation explorer.

Сценарий: UI Automation explorer.

* Hi! In this lesson, I will tell you about the UI Automation explorer. Let's open the second copy of Vanessa in training mode.
		И я открываю Vanessa Automation в режиме обучения

* The UI Automation explorer shows the element tree of any Windows window.
		И Пауза 1
* It allows you to select a 1C process, a process window, view element properties and get ready-to-use Gherkin steps.
		И Пауза 1
* The UI Automation explorer is in the "Tools" group.
		И Я делаю подсветку элемента формы VA по имени "ГруппаVanessaEditorИнструменты" "Tools"
		И Пауза 0.5
		И я делаю клик по элементу формы VA UI Automation 'ЭтотСеанс' 'ГруппаVanessaEditorИнструменты'
		И Пауза 1
		И Я делаю подсветку элемента VA "VanessaEditorИсследовательUIAutomation" "UI Automation explorer" и перемещаю курсор
		И Пауза 0.5
		И я делаю клик по элементу формы VA UI Automation 'ЭтотСеанс' 'VanessaEditorИсследовательUIAutomation'
		И Пауза 2

* In the opened window, select a 1C process and its window. The element tree is loaded completely.
		И Пауза 1
* When an element is selected, its properties and steps are shown; the steps can be copied into a scenario.
		И Пауза 1
* That's it, move on to the next lesson of the interactive help.
		И Пауза 1
