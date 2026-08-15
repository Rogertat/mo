Datalayer Documentation

# Citibank Project

\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_**\_\_

# Datalayer Structure

## On Form Load

adobeDataLayer.push({

"event": "formLoad",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Start

adobeDataLayer.push({

"event": "formStart",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Complete

adobeDataLayer.push({

"event": "formComplete",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Steps Complete

adobeDataLayer.push({

"event": "formStepsComplete",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Abandonment

adobeDataLayer.push({

"event": "formAbandonment",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Form Completion Time

adobeDataLayer.push({

"event": "formCompletionTime",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Validation Errors

adobeDataLayer.push({

"event": "formValidationError",

"form": {

"name": "&lt;Form Name&gt;",

"category": "&lt;Form Category&gt;",

"applicationStatus": "&lt;Application Status&gt;",

"fieldAbandonment": "&lt;Field Abandonment&gt;",

"validationError": "&lt;Validation Error Name with Field Name&gt;"

}

});

## On Internal Campaign Click

adobeDataLayer.push({

"event": "internalcampaignClick",

"internalCampaign": {

"category": "&lt;Internal Campaign Category&gt;",

"title": "&lt;Internal Campaign Title&gt;",

"ctatext": "&lt;Internal Campaign CTA Text&gt;",

"slot": "&lt;Internal Campaign Slot&gt;"

}

});

## On Searches with Result

adobeDataLayer.push({

"event": "searcheswithResult",

"searches": {

"withResult": "&lt;Search Keyword&gt;"

}

});

## On Searches without Result

adobeDataLayer.push({

"event": "searcheswithoutResult",

"searches": {

"withoutResult": "&lt;Search Keyword&gt;"

}

});

## On Search Result Click

adobeDataLayer.push({

"event": "searchresultClick",

"search": {

"resultClick": "&lt;Search Keyword&gt;"

}

});