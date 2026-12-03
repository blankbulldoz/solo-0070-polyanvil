from .identity import digest, plain


def seal(field, operation, arguments, result):
    request = plain({'p':field.p, 'operation':operation, 'arguments':arguments})
    contents = {'schema':1, 'request':request, 'result':plain(result), 'input_id':digest(request)}
    return {**contents, 'receipt_id':digest(contents)}
