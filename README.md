# virtual-robot-connection

Módulo educativo ROS 2 Jazzy 0.2.0. Ubuntu Server 24.04 ARM64 y Python 3.12. Requiere servidor `ros2-virtual-lab` con protocolo V2; V0.1 permanece disponible para el cliente antiguo.

## 1. Objetivo del paquete

Abre el WebSocket V2, registra al participante, conserva la sesión, recibe hardware crudo y transmite velocidades de rueda.

## 2. Función dentro del robot

Connection no se suscribe a /cmd_vel ni publica /scan, /encoders o /odom. Sin Motors, el robot queda detenido. El servidor limita las ruedas a ±15 rad/s y aplica watchdog de 0,5 s.

## 3. Diagrama de comunicación

```text
Servidor ⇄ Connection → /clock, /hw/lidar_raw, /hw/encoder_raw; /hw/wheel_cmd → Connection → servidor
```

## 4. Dependencias y requisitos previos

Clone antes virtual-robot-interfaces. Requiere python3-websockets, python3-yaml y el servidor Windows V2. Antes clone también `virtual-robot-interfaces`. En la Raspberry cargue solo `/opt/ros/jazzy/setup.bash` antes de compilar. No cargue simultáneamente el workspace V0.1.

## 5. Tópicos publicados

/clock — rosgraph_msgs/msg/Clock, fiable; /robot/status — std_msgs/msg/String, fiable; /hw/lidar_raw — sensor_msgs/msg/LaserScan, best effort; /hw/encoder_raw — virtual_robot_interfaces/msg/EncoderRaw, fiable.

## 6. Tópicos suscritos

/hw/wheel_cmd — sensor_msgs/msg/JointState, fiable; name = [left_wheel_joint, right_wheel_joint], velocity en rad/s.

## 7. Parámetros

server_host, server_port, participant_name, robot_config_path, command_hz y wheel_command_timeout_s. Los valores iniciales están en `config/` cuando corresponde. La configuración física integrada reside en `virtual-robot-description/config/robot.yaml`.

## 8. Descarga mediante git clone

En una terminal **Linux de la Raspberry**:

```bash
mkdir -p ~/ros2_ws/src
cd ~/ros2_ws
git clone https://github.com/ccFierro/virtual-robot-connection.git src/virtual-robot-connection
```

Para Interfaces revise la matriz de dependencias de la guía general antes de compilar.

## 9. Instalación de dependencias mediante rosdep

Desde `~/ros2_ws`:

```bash
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths src --ignore-src -y
rosdep check --from-paths src --ignore-src
```

No continúe si `rosdep check` informa una dependencia sin resolver.

## 10. Compilación mediante colcon

Desde `~/ros2_ws`:

```bash
colcon build --symlink-install --packages-select virtual_robot_connection
```

## 11. Carga del workspace

En **cada nueva terminal Linux**:

```bash
source /opt/ros/jazzy/setup.bash
source ~/ros2_ws/install/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
```

No se añade `~/ros2_ws/install/setup.bash` a `.bashrc`: el docente ejecuta `source` conscientemente.

## 12. Ejecución

Con el entorno anterior cargado y desde `~/ros2_ws`:

```bash
ros2 launch virtual_robot_connection connection.launch.py server_host:=192.168.1.130 participant_name:=docente01
```

En Windows abra `virtual_lab.ttt` en CoppeliaSim y ejecute `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\\scripts\\start_server.ps1` desde el repositorio principal. Sustituya 192.168.1.130 por la IP Windows actual.

## 13. Comprobación de funcionamiento

En otra terminal Linux, tras cargar el entorno:

```bash
ros2 topic echo --once /robot/status
ros2 topic echo --once /hw/encoder_raw
ros2 topic info /hw/lidar_raw -v
```

## 14. Comandos de diagnóstico

Desde `~/ros2_ws`:

```bash
ros2 node list
ros2 topic list
ros2 pkg prefix virtual_robot_connection
```

Compruebe también el estado del servidor Windows y `bash ~/ros2-virtual-lab/scripts/check_connection.sh 192.168.1.130 8765` si conserva el repositorio principal en la Raspberry.

## 15. Ejercicio breve de configuración

Cambie name y color_rgba en config/robot.yaml; reinicie connection y observe el robot nuevo.

## 16. Errores frecuentes

Si no aparece el robot, revise IP/puerto y la escena CoppeliaSim. Si la sesión expira, el nodo vuelve a ingresar. Si `ros2 pkg prefix` no encuentra el paquete, vuelva a compilar y a ejecutar `source ~/ros2_ws/install/setup.bash`. No use `set -u` mientras carga los setup de ROS 2 Jazzy.
