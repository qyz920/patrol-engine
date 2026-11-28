from setuptools import find_packages, setup

package_name = 'time_provider'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(),
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Yizhou QIAN',
    maintainer_email='qyz920@users.noreply.github.com',
    description='Calibrated wall-clock provider node',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'time_provider_node = time_provider.time_provider_node:main',
        ],
    },
)
