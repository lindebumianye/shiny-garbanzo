@rem 青茅山 · 安卓端 Gradle Wrapper 启动器（Windows）
@if "%DEBUG%" == "" @echo off
setlocal
set DIRNAME=%~dp0
set JAR=%DIRNAME%gradle\wrapper\gradle-wrapper.jar
if not exist "%JAR%" goto nojar
if defined JAVA_HOME (set JAVACMD=%JAVA_HOME%\bin\java.exe) else (set JAVACMD=java.exe)
"%JAVACMD%" -Xmx64m -classpath "%JAR%" org.gradle.wrapper.GradleWrapperMain %*
goto end
:nojar
echo 缺少 gradle\wrapper\gradle-wrapper.jar，请执行 gradle wrapper --gradle-version 8.9 1>&2
exit /b 1
:end
endlocal
