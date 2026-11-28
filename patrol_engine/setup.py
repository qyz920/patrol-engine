import os
from glob import glob

from setuptools import find_packages, setup

package_name = 'patrol_engine'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*')),
        ('share/' + package_name + '/launch', glob('launch/*.py')),
    ],
    install_requires=['setuptools', 'pyyaml'],
    zip_safe=True,
    maintainer='Yizhou QIAN',
    maintainer_email='qyz920@users.noreply.github.com',
    description='Behavior-tree based patrol scheduling engine',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'tree_engine_node = patrol_engine.tree_engine:main',
        ],
    },
)
