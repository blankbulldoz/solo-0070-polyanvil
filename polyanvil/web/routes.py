from polyanvil.service.engine import run
from polyanvil.service.samples import samples
from polyanvil.proof.verify import verify
from polyanvil.proof.compare import compare
from polyanvil.service.inputs import object_fields


def compare_requests(data):
    object_fields(data, ('left','right'))
    return compare(data['left'],data['right'])

GET = {'/anvil/v1/samples':samples}
POST = {'/anvil/v1/run':run, '/anvil/v1/verify':verify, '/anvil/v1/compare':compare_requests}
