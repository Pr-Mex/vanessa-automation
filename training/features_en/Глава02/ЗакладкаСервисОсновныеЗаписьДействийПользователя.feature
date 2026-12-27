# language: ru

@lessons

Функционал: Интерактивная справка. Запись действий пользователя

Сценарий: Запись действий пользователя

* Hi! In this lesson, I will tell you about user actions recording settings. Let's open the second copy of Vanessa in training mode.
		И я открываю Vanessa Automation в режиме обучения
		
* These settings are located here.
		И я делаю клик по элементу формы VA UI Automation 'ЭтотСеанс' 'ГруппаНастройки' UI Automation
		И Пауза 1
		И я делаю клик по элементу формы VA UI Automation 'ЭтотСеанс' 'ГруппаVanessaEditorЗаписьДействийПользователя' UI Automation
		И Пауза 1
		И я делаю подсветку нескольких элементов VA с их заголовком "User actions recording settings" UI Automation
			| 'Name'                                               |
			| 'СпособПоискаЭлементовФормы'                        |
			| 'ПоказыватьОкноОстановкиЗаписиДействийПользователя' |
			| 'УбиратьПробелПередЗвездочкойВЗаголовкеОкна'        |

* Choose how recorded steps find form elements.
		И я делаю подсветку нескольких элементов VA с их заголовком "How to search for form elements in steps" UI Automation
			| 'Name'                                               |
			| 'СпособПоискаЭлементовФормы'                        |
* By title uses the text displayed on the form.
* If a title is missing or duplicated, Vanessa Automation uses the internal name.
* By name uses internal element names directly.
		И я делаю подсветку нескольких элементов VA с их заголовком "How to search for form elements in steps" UI Automation
			| 'Name'                                               |
			| 'СпособПоискаЭлементовФормы'                        |
* By selector includes parent groups and pages in the path.
* This distinguishes buttons with the same name in different sections of the home page.
* Copy the full path of a selected element from the form explorer.
		И я делаю подсветку нескольких элементов VA с их заголовком "How to search for form elements in steps" UI Automation
			| 'Name'                                               |
			| 'СпособПоискаЭлементовФормы'                        |

* The next checkbox defines if a special window will be shown at the top of the screen while recording user actions.
		И я делаю подсветку нескольких элементов VA с их заголовком "Show recording termination window" UI Automation
			| 'Name'                                               |
			| 'ПоказыватьОкноОстановкиЗаписиДействийПользователя' |
* This window allows to quickly and conveniently stop recording. This will generate the script steps according to the actions performed.
* A significant point. For this option to work, enable VanessaExt external component.
* This checkbox is also recommended to leave enabled.
		И я делаю подсветку нескольких элементов VA с их заголовком "Show recording termination window" UI Automation
			| 'Name'                                               |
			| 'ПоказыватьОкноОстановкиЗаписиДействийПользователя' |

* The last checkbox defines if the space before the star in the window title is removed while recording user actions.
		И я делаю подсветку нескольких элементов VA с их заголовком "Remove space before the star in the window title" UI Automation
			| 'Name'                                               |
			| 'УбиратьПробелПередЗвездочкойВЗаголовкеОкна'        |
* When a form has unsaved changes, a modification mark appears at the end of its title - a space and the star character.
* If the checkbox is set, this space is removed while recording: the step contains "Title (creation)*".
* Such a step matches both the modified and the unmodified form.
* If the checkbox is removed, the title is recorded as the platform shows it: "Title (creation) *".
* A significant point. When recording user actions at the request of an AI agent, the space is always removed regardless of the checkbox.
* This checkbox is also recommended to leave enabled.
		И я делаю подсветку нескольких элементов VA с их заголовком "Remove space before the star in the window title" UI Automation
			| 'Name'                                               |
			| 'УбиратьПробелПередЗвездочкойВЗаголовкеОкна'        |

* That's it, move on to the next lesson of the interactive help.






