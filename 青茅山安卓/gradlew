#!/usr/bin/env sh
# 青茅山 · 安卓端 Gradle Wrapper 启动器（Gradle 8.9）
set -e
APP_HOME=$(cd "$(dirname "$0")" >/dev/null 2>&1 && pwd)
JAR="$APP_HOME/gradle/wrapper/gradle-wrapper.jar"
if [ ! -f "$JAR" ]; then
  echo "缺少 gradle/wrapper/gradle-wrapper.jar" >&2
  echo "在有 Gradle 8.9 的机器上执行：gradle wrapper --gradle-version 8.9" >&2
  exit 1
fi
if [ -n "$JAVA_HOME" ] && [ -x "$JAVA_HOME/bin/java" ]; then
  JAVACMD="$JAVA_HOME/bin/java"
else
  JAVACMD=java
fi
exec "$JAVACMD" -Xmx64m -classpath "$JAR" org.gradle.wrapper.GradleWrapperMain "$@"
