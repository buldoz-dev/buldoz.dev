# License

Buldoz is licensed under the
[Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0): the
engine, the Python SDK and libraries, and the AWS provider.

Exceptions, each with its own notice in the repository:

- the Terraform plugin protocol definitions (`tfplugin5`, `tfplugin6`) and
  go-plugin's service definitions are vendored unmodified from OpenTofu and
  go-plugin under the **MPL-2.0**, and so are the Python stubs generated
  from them;
- provider metadata derived from MPL-licensed sources ships in a separate
  MPL-licensed package.

License texts:
[buldoz](https://github.com/buldoz-dev/buldoz/blob/main/LICENSE),
[buldoz-python](https://github.com/buldoz-dev/buldoz-python/blob/main/LICENSE),
[buldoz-aws](https://github.com/buldoz-dev/buldoz-aws/blob/main/LICENSE).
