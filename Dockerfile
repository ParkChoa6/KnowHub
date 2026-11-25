FROM maven:3.9.9-eclipse-temurin-21 AS build
WORKDIR /app

COPY pom.xml .
COPY deploy/maven-settings.xml /app/maven-settings.xml
RUN mvn -B -ntp -s /app/maven-settings.xml dependency:go-offline

COPY src ./src
RUN mvn -B -ntp -s /app/maven-settings.xml -DskipTests package

FROM eclipse-temurin:21-jre-jammy
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY --from=build /app/target/*.jar app.jar

EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
