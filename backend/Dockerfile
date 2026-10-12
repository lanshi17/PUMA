FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
RUN mvn -B dependency:go-offline
COPY src ./src
RUN mvn -B -DskipTests package

FROM eclipse-temurin:21-jre
RUN groupadd --system puma && useradd --system --gid puma --create-home puma
WORKDIR /app
RUN mkdir -p /app/storage && chown -R puma:puma /app
COPY --from=build --chown=puma:puma /build/target/puma-backend-0.1.0.jar /app/puma.jar
USER puma
ENV PUMA_BACKEND_HOST=0.0.0.0
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/puma.jar"]
