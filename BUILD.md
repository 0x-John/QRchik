# Сборка QRchik 1.0.0

Выпуск собран на Windows x64 с Python 3.12.16 и Inno Setup 7.1.0 x64. Версии пакетов зафиксированы в requirements-lock.txt. Для сборки распакуйте архив в отдельную папку, например C:\QRbuild, и откройте PowerShell в каталоге с build.py. Подставьте путь к своему ISCC.exe.

```powershell
py -3.12 -m venv ..\venv
$py = "..\venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m pip check
& $py -X utf8 -m pytest -q
& $py -X utf8 package_release.py --iscc "C:\Tools\InnoSetup\ISCC.exe" --work ..\build --output ..\release
```

Используйте новые папки для каждой сборки. Скрипт проверяет список исходных файлов, запускает PyInstaller и Inno Setup, создаёт установщик, архив исходников и контрольные суммы. Время компиляции и метаданные могут менять хеши разных сборок. Опция --test-setup дополнительно создаёт в рабочей папке тестовый установщик без регистрации и ярлыков.

Для проверки собранного приложения без рабочего профиля выполните следующую команду из каталога исходников.

```powershell
Start-Process -FilePath "..\build\payload\Keylock.exe" -ArgumentList "--self-test-report ..\smoke.json" -WindowStyle Hidden -Wait
Get-Content ..\smoke.json
```

Список файлов выпуска находится в source-files.txt. Обновляйте его при изменении состава проекта. Версию меняйте согласованно в keylock/__init__.py, assets/windows-version.txt, installer/Keylock.iss и README.md. Идентификатор приложения, installed.marker и путь к профилю участвуют в обновлении установленной копии. Версия формата хранилища задаётся отдельно.

В исходниках сохранены тесты на синтетических данных. Для демонстрации интерфейса без рабочего профиля запустите `& $py main.py --design-demo`. Уведомления о компонентах находятся в THIRD_PARTY_NOTICES.md и licenses.

