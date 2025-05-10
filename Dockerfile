# Using Python 3.8 (Base Image)
FROM python:3.10

# The environment variable ensures that the python output is set straight
# to the terminal without buffering it first
ENV PYTHONUNBUFFERED 1

# Gets the gpg signature of the psql repo
RUN wget --quiet -O - https://www.postgresql.org/media/keys/ACCC4CF8.asc | apt-key add -

# Installs lsb-release
RUN apt-get update && apt-get -y install lsb-release

# Upgrade pip
RUN pip install --upgrade pip

# Create root directory for our project in the container
RUN mkdir /app

# Set the working directory to /app
WORKDIR /app

# Copy only the requirements.txt first (this helps to cache layers)
COPY requirements.txt /app/requirements.txt

# Install the Python packages specified in requirements.txt
RUN pip install -r requirements.txt

# Copy the rest of the project files into the container (after installing dependencies)
COPY . /app/
