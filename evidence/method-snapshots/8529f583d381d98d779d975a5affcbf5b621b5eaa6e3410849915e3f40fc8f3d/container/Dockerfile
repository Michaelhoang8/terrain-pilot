FROM ros:jazzy-ros-base-noble@sha256:5147d3ae250ce754afd399f6bfec15b33dd4e473ca357e30432a3182031bfad6

RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-jazzy-nav2-planner=1.3.14-1noble.20261109.090519 \
    ros-jazzy-nav2-controller=1.3.14-1noble.20261109.090518 \
    ros-jazzy-nav2-navfn-planner=1.3.14-1noble.20261109.090519 \
    ros-jazzy-nav2-regulated-pure-pursuit-controller=1.3.14-1noble.20261109.090520 \
    python3-numpy python3-yaml \
    && dpkg-query -W -f='${Package}\t${Version}\n' > /opt/terrain-packages.tsv \
    && rm -rf /var/lib/apt/lists/*

LABEL io.terrain-pilot.image="jazzy-nav2-1.3.14"
ENV ROS_DOMAIN_ID=119 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST RMW_IMPLEMENTATION=rmw_fastrtps_cpp
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ROS_LOG_DIR=/output/ros-logs
WORKDIR /app
