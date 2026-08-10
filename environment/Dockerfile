FROM eclipse-temurin:17-jdk

# The production scheduler runs in Asia/Kolkata; the report must still bucket by UTC date.
ENV TZ=Asia/Kolkata

WORKDIR /app

COPY app/ /app/

RUN chmod +x /app/build.sh /app/run.sh && /app/build.sh
