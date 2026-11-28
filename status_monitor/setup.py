from setuptools import find_packages, setup

package_name = 'status_monitor'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(),
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Yizhou QIAN',
    maintainer_email='qyz920@users.noreply.github.com',
    description='Node liveness monitor (heartbeat + lifecycle state)',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'status_monitor_node = status_monitor.status_monitor_node:main',
        ],
    },
)
