FROM apache/airflow:2.9.2

USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps \
 && apt-get clean && rm -rf /var/lib/apt/lists/* \
 && ln -sfn "$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")" /usr/lib/jvm/immoscope-java
# Lien indépendant de l'architecture : arm64 sur Mac, amd64 sur la VM GCE.
ENV JAVA_HOME=/usr/lib/jvm/immoscope-java
# Connecteur GCS « shaded » (sans conflit Guava avec Spark), utilisé quand DATALAKE_URI=gs://...
RUN mkdir -p /opt/spark-jars \
 && curl -fsSL -o /opt/spark-jars/gcs-connector-hadoop3-2.2.21.jar \
    https://storage.googleapis.com/hadoop-lib/gcs/gcs-connector-hadoop3-2.2.21.jar

USER airflow
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements.txt
